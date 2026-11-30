"""Тесты экспорта черновиков заказов в CSV и единый ZIP-архив."""

from __future__ import annotations

import csv
import io
import unittest
import zipfile

from smartzakup import apply_manual_override, load_dataset, run_plan
from smartzakup.demo_generator import generate_preset
from smartzakup.engine.exporter import (
    build_supplier_orders,
    export_all_orders_zip,
    export_summary_csv,
    export_supplier_order_csv,
)


class ExporterTestCase(unittest.TestCase):
    """Проверка формата и согласованности экспортных файлов."""

    def test_csv_and_zip_export_matches_plan_and_manual_edits(self) -> None:
        info, files = generate_preset("control_3")
        dataset = load_dataset(files, calc_date=info.calc_date)
        result = run_plan(
            files,
            calc_date=info.calc_date,
            history_days=info.history_days,
            coverage_period=info.coverage_period,
            budget=info.default_budget,
        )

        orders = build_supplier_orders(result)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["supplier_code"], "SUP-01")
        self.assertEqual(orders[0]["total_qty"], 35)
        self.assertAlmostEqual(orders[0]["total_cost"], 9000.0, places=2)

        fname, content = export_supplier_order_csv(result, "SUP-01")
        self.assertEqual(fname, "order_SUP-01_2026-11-30.csv")
        self.assertTrue(content.startswith(b"\xef\xbb\xbf"))

        rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(
            rows[0],
            ["Товар", "Код товара", "Единица измерения", "Количество", "Цена", "Сумма"],
        )
        self.assertEqual(rows[1], ["Молоко 2.5% 1л", "SKU-001", "шт", "15", "200.00", "3000.00"])
        self.assertEqual(rows[2], ["Хлеб белый 450г", "SKU-002", "шт", "20", "300.00", "6000.00"])
        self.assertEqual(len(rows), 3)

        # Меняем количество вручную и убеждаемся, что экспорт совпадает с изменённым планом
        apply_manual_override(result, dataset, "SKU-001", planned_qty=22)
        _, updated_csv = export_supplier_order_csv(result, "SUP-01")
        updated_rows = list(csv.reader(io.StringIO(updated_csv.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(updated_rows[1][3], "22")
        self.assertEqual(updated_rows[1][5], "4400.00")

        # Сводный CSV и ZIP-архив
        sum_name, sum_bytes = export_summary_csv(result)
        self.assertEqual(sum_name, "summary_2026-11-30.csv")
        self.assertTrue(sum_bytes.startswith(b"\xef\xbb\xbf"))

        zip_name, zip_bytes = export_all_orders_zip(result)
        self.assertEqual(zip_name, "orders_2026-11-30.zip")
        with zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r") as zf:
            names = set(zf.namelist())
            self.assertEqual(names, {"order_SUP-01_2026-11-30.csv", "summary_2026-11-30.csv"})
            self.assertEqual(zf.read("order_SUP-01_2026-11-30.csv"), updated_csv)
            self.assertEqual(zf.read("summary_2026-11-30.csv"), sum_bytes)

    def test_summary_csv_includes_unmet_and_no_supplier_from_verify_20(self) -> None:
        info, files = generate_preset("verify_20")
        result = run_plan(
            files,
            calc_date=info.calc_date,
            history_days=info.history_days,
            coverage_period=info.coverage_period,
            budget=info.default_budget,
        )
        _, sum_bytes = export_summary_csv(result)
        rows = list(csv.reader(io.StringIO(sum_bytes.decode("utf-8-sig")), delimiter=";"))
        sku_codes_in_summary = {r[0] for r in rows[1:]}
        # SKU-009 без поставщика и необеспеченные позиций обязаны попасть в сводку
        self.assertIn("SKU-009", sku_codes_in_summary)


if __name__ == "__main__":
    unittest.main()
