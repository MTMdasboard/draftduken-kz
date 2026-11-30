"""Тесты парсера, автоопределения кодировок/разделителей и строгой валидации CSV."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from smartzakup import ValidationError, load_dataset, load_dataset_from_dir


def _base_files() -> dict[str, bytes | str]:
    return {
        "products.csv": (
            "sku_code,name,category,unit,retail_price,is_active\n"
            "SKU-1,Молоко 2.5%,Молочные,шт,320.00,1\n"
            "SKU-2,Хлеб белый,Хлеб,шт,200.00,1"
        ),
        "sales.csv": (
            "date,sku_code,qty_sold\n"
            "2026-11-28,SKU-1,4\n"
            "2026-11-29,SKU-1,6\n"
            "2026-11-29,SKU-2,5"
        ),
        "stocks.csv": (
            "snapshot_date,sku_code,available_qty\n"
            "2026-11-30,SKU-1,10\n"
            "2026-11-30,SKU-2,5"
        ),
        "suppliers.csv": (
            "supplier_code,name,lead_time_days\n"
            "SUP-1,Поставщик Один,1"
        ),
        "supplier_offers.csv": (
            "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to,in_stock\n"
            "SUP-1,SKU-1,200.00,1,2026-11-25,2026-12-05,1\n"
            "SUP-1,SKU-2,120.00,1,2026-11-25,2026-12-05,1"
        ),
    }


class LoadersTestCase(unittest.TestCase):
    """Проверка загрузки и валидации входных CSV-таблиц."""

    def test_encodings_semicolon_case_insensitive_and_decimal_comma(self) -> None:
        files: dict[str, bytes | str] = {
            "products.csv": (
                " SKU_CODE ; Name ; Category ; Unit ; Retail_Price ; Is_Active ; extra_col \n"
                "SKU-1;Молоко 1л;Молочные;шт;320,50;да;ignored\n"
                "SKU-2;Хлеб;Выпечка;шт;200.00;true;ignored"
            ).encode("utf-8-sig"),
            "sales.csv": (
                "date;sku_code;qty_sold\n"
                "2026-11-29;SKU-1;3\n"
                "2026-11-29;SKU-1;2"
            ).encode("cp1251"),
            "stocks.csv": (
                "snapshot_date;sku_code;available_qty\n"
                "2026-11-30;SKU-1;10"
            ).encode("cp1251"),
            "suppliers.csv": "supplier_code;name;lead_time_days\nSUP-1;Алатау Опт;1".encode("cp1251"),
            "supplier_offers.csv": (
                "supplier_code;sku_code;unit_price;pack_multiple;price_date;valid_to;in_stock\n"
                "SUP-1;SKU-1;210,25;6;2026-11-25;2026-12-05;нет"
            ).encode("utf-8"),
        }

        ds = load_dataset(files)
        self.assertEqual(ds.snapshot_date, date(2026, 11, 30))
        self.assertAlmostEqual(ds.products["SKU-1"].retail_price, 320.50, places=2)
        self.assertTrue(ds.products["SKU-1"].is_active)
        # Суммирование продаж за одну дату
        self.assertAlmostEqual(ds.sales_by_sku["SKU-1"][date(2026, 11, 29)], 5.0, places=6)
        self.assertFalse(ds.offers[0].in_stock)
        # Предупреждения: нет daily_stocks, нет baseline_prices, нет строки SKU-2 в stocks.csv
        codes = {w.code for w in ds.load_warnings}
        self.assertIn("missing_daily_stocks", codes)
        self.assertIn("missing_baseline_prices", codes)
        self.assertIn("missing_stock_row", codes)

    def test_missing_required_file_and_column(self) -> None:
        files = _base_files()
        del files["suppliers.csv"]
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        self.assertEqual(ctx.exception.issues[0].file, "suppliers.csv")

        files2 = _base_files()
        files2["products.csv"] = "sku_code,name,category,unit\nSKU-1,Молоко,Молочные,шт"
        with self.assertRaises(ValidationError) as ctx2:
            load_dataset(files2)
        issue = ctx2.exception.issues[0]
        self.assertEqual((issue.file, issue.row, issue.column), ("products.csv", 1, "retail_price"))

    def test_validation_errors_with_file_row_column(self) -> None:
        # 1. Некорректный формат даты (без дефисов)
        files = _base_files()
        files["sales.csv"] = "date,sku_code,qty_sold\n20261129,SKU-1,5"
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        self.assertEqual((ctx.exception.issues[0].file, ctx.exception.issues[0].row, ctx.exception.issues[0].column), ("sales.csv", 2, "date"))

        # 2. Отрицательный остаток
        files = _base_files()
        files["stocks.csv"] = "snapshot_date,sku_code,available_qty\n2026-11-30,SKU-1,-1"
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        self.assertEqual((ctx.exception.issues[0].file, ctx.exception.issues[0].row, ctx.exception.issues[0].column), ("stocks.csv", 2, "available_qty"))

        # 3. Нецелая кратность / цена <= 0
        files = _base_files()
        files["supplier_offers.csv"] = (
            "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
            "SUP-1,SKU-1,0,1.5,2026-11-25,2026-12-05"
        )
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        cols = {(i.file, i.row, i.column) for i in ctx.exception.issues}
        self.assertIn(("supplier_offers.csv", 2, "unit_price"), cols)
        self.assertIn(("supplier_offers.csv", 2, "pack_multiple"), cols)

        # 4. valid_to < valid_from
        files = _base_files()
        files["supplier_offers.csv"] = (
            "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_from,valid_to\n"
            "SUP-1,SKU-1,100,1,2026-11-25,2026-11-26,2026-11-25"
        )
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        self.assertEqual((ctx.exception.issues[0].file, ctx.exception.issues[0].row, ctx.exception.issues[0].column), ("supplier_offers.csv", 2, "valid_to"))

        # 5. Дубликат (supplier_code, sku_code, price_date) в одном файле
        files = _base_files()
        files["supplier_offers.csv"] = (
            "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
            "SUP-1,SKU-1,200,1,2026-11-25,2026-12-05\n"
            "SUP-1,SKU-1,210,1,2026-11-25,2026-12-05"
        )
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        self.assertEqual((ctx.exception.issues[0].file, ctx.exception.issues[0].row, ctx.exception.issues[0].column), ("supplier_offers.csv", 3, "price_date"))

        # 6. Неизвестные sku_code и supplier_code
        files = _base_files()
        files["supplier_offers.csv"] = (
            "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
            "SUP-999,SKU-999,200,1,2026-11-25,2026-12-05"
        )
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        cols = {(i.file, i.row, i.column) for i in ctx.exception.issues}
        self.assertIn(("supplier_offers.csv", 2, "supplier_code"), cols)
        self.assertIn(("supplier_offers.csv", 2, "sku_code"), cols)

        # 7. Две snapshot_date в stocks.csv и несовпадение calc_date
        files = _base_files()
        files["stocks.csv"] = (
            "snapshot_date,sku_code,available_qty\n"
            "2026-11-30,SKU-1,10\n"
            "2026-11-29,SKU-2,5"
        )
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        self.assertEqual((ctx.exception.issues[0].file, ctx.exception.issues[0].row, ctx.exception.issues[0].column), ("stocks.csv", 3, "snapshot_date"))

        files = _base_files()
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files, calc_date=date(2026, 12, 1))
        self.assertEqual((ctx.exception.issues[0].file, ctx.exception.issues[0].column), ("stocks.csv", "snapshot_date"))

        # 8. sales.date >= calc_date при первичной загрузке
        files = _base_files()
        files["sales.csv"] = "date,sku_code,qty_sold\n2026-11-30,SKU-1,5"
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        self.assertEqual((ctx.exception.issues[0].file, ctx.exception.issues[0].row, ctx.exception.issues[0].column), ("sales.csv", 2, "date"))

        # 9. Отрицательный lead_time_days и ошибки в baseline_prices.csv / purchase_invoices.csv
        files = _base_files()
        files["suppliers.csv"] = (
            "supplier_code,name,lead_time_days\n"
            "SUP-1,Пост,1\n"
            "SUP-2,Плохой,-1"
        )
        files["baseline_prices.csv"] = (
            "sku_code,baseline_price,price_date,source\n"
            "SKU-1,0,2026-11-01,база\n"
            "SKU-1,210,2026-11-01,база"
        )
        files["purchase_invoices.csv"] = (
            "invoice_date,supplier_code,sku_code,unit_price,qty\n"
            "2026-11-20,SUP-1,SKU-1,190,0"
        )
        with self.assertRaises(ValidationError) as ctx:
            load_dataset(files)
        cols = {(i.file, i.row, i.column) for i in ctx.exception.issues}
        self.assertIn(("suppliers.csv", 3, "lead_time_days"), cols)
        self.assertIn(("baseline_prices.csv", 2, "baseline_price"), cols)
        self.assertIn(("baseline_prices.csv", 3, "sku_code"), cols)
        self.assertIn(("purchase_invoices.csv", 2, "qty"), cols)

    def test_load_dataset_from_dir(self) -> None:
        files = _base_files()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            for fname, content in files.items():
                assert isinstance(content, str)
                (tmp_path / fname).write_text(content, encoding="utf-8")
            ds = load_dataset_from_dir(tmp_path)
            self.assertEqual(ds.snapshot_date, date(2026, 11, 30))
            self.assertEqual(len(ds.products), 2)


if __name__ == "__main__":
    unittest.main()
