"""Тесты точного воспроизведения 3 контрольных примеров из раздела 6 ТЗ v0.2."""

from __future__ import annotations

import unittest
from datetime import date, timedelta

from smartzakup import run_plan
from smartzakup.demo_generator import generate_preset


def _make_daily_sales(calc_date: date, sku_qty: list[tuple[str, float]], days: int = 30) -> str:
    rows = ["date,sku_code,qty_sold"]
    for offset in range(days, 0, -1):
        dt_s = (calc_date - timedelta(days=offset)).isoformat()
        for sku, qty in sku_qty:
            rows.append(f"{dt_s},{sku},{qty}")
    return "\n".join(rows)


class ControlExamplesTestCase(unittest.TestCase):
    """Проверка точности расчётов на всех трёх контрольных примерах ТЗ v0.2."""

    def test_control_example_1_basic(self) -> None:
        info, files = generate_preset("control_3")
        result = run_plan(
            files,
            calc_date=info.calc_date,
            history_days=info.history_days,
            coverage_period=info.coverage_period,
            budget=info.default_budget,
            dataset_name=info.name,
        )

        milk = result.items_by_sku["SKU-001"]
        bread = result.items_by_sku["SKU-002"]
        pasta = result.items_by_sku["SKU-003"]

        self.assertAlmostEqual(bread.coverage_days or 0.0, 1.0, places=6)
        self.assertAlmostEqual(milk.coverage_days or 0.0, 2.0, places=6)
        self.assertAlmostEqual(pasta.coverage_days or 0.0, 10.0, places=6)

        self.assertEqual(bread.order_qty, 20)
        self.assertAlmostEqual(bread.order_cost, 6000.0, places=2)
        self.assertEqual(milk.order_qty, 30)
        self.assertAlmostEqual(milk.order_cost, 6000.0, places=2)
        self.assertEqual(pasta.order_qty, 0)
        self.assertAlmostEqual(pasta.order_cost, 0.0, places=2)
        self.assertAlmostEqual(result.summary.total_need_cost, 12000.0, places=2)

        # Приоритет бюджета: Хлеб (1 дн.) -> Молоко (2 дн.)
        self.assertEqual(bread.priority_rank, 1)
        self.assertEqual(milk.priority_rank, 2)
        self.assertIsNone(pasta.priority_rank)

        self.assertEqual(bread.planned_qty, 20)
        self.assertAlmostEqual(bread.planned_cost, 6000.0, places=2)
        self.assertEqual(milk.planned_qty, 15)
        self.assertAlmostEqual(milk.planned_cost, 3000.0, places=2)
        self.assertEqual(milk.unmet_qty, 15)
        self.assertAlmostEqual(milk.unmet_cost, 3000.0, places=2)
        self.assertEqual(pasta.planned_qty, 0)

        self.assertAlmostEqual(result.summary.total_planned_cost, 9000.0, places=2)
        self.assertAlmostEqual(result.summary.remaining_budget, 0.0, places=2)
        self.assertAlmostEqual(result.summary.baseline_basket_cost or 0.0, 9700.0, places=2)
        self.assertAlmostEqual(result.summary.basket_diff or 0.0, 700.0, places=2)

    def test_control_example_2_inevitable_deficit(self) -> None:
        calc = date(2026, 11, 30)
        calc_s = calc.isoformat()
        pdate_s = (calc - timedelta(days=2)).isoformat()
        vto_s = (calc + timedelta(days=10)).isoformat()

        files = {
            "products.csv": "sku_code,name,category,unit,retail_price\nSKU-1,Товар А,Категория,шт,200.00",
            "sales.csv": _make_daily_sales(calc, [("SKU-1", 10)], days=30),
            "stocks.csv": f"snapshot_date,sku_code,available_qty\n{calc_s},SKU-1,5",
            "suppliers.csv": (
                "supplier_code,name,lead_time_days\n"
                "SUP-A,Поставщик А,3\n"
                "SUP-B,Поставщик Б,1"
            ),
            "supplier_offers.csv": (
                "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
                f"SUP-A,SKU-1,100.00,1,{pdate_s},{vto_s}\n"
                f"SUP-B,SKU-1,115.00,1,{pdate_s},{vto_s}"
            ),
        }

        result = run_plan(files, calc_date=calc, history_days=30, coverage_period=4, budget=100000.0)
        item = result.items_by_sku["SKU-1"]

        self.assertAlmostEqual(item.coverage_days or 0.0, 0.5, places=6)
        self.assertEqual(item.supplier_code, "SUP-B")
        self.assertAlmostEqual(item.projected_stock, 0.0, places=6)
        self.assertAlmostEqual(item.raw_need, 40.0, places=6)
        self.assertEqual(item.order_qty, 40)
        self.assertAlmostEqual(item.order_cost, 4600.0, places=2)
        self.assertEqual(item.planned_qty, 40)
        self.assertTrue(item.has_deficit_risk)
        self.assertAlmostEqual(item.deficit_days, 0.5, places=6)
        self.assertAlmostEqual(item.lost_sales_qty, 5.0, places=6)
        self.assertTrue(any(w.code == "inevitable_deficit" for w in item.warnings))

    def test_control_example_3_pack_multiple_timely(self) -> None:
        calc = date(2026, 11, 30)
        calc_s = calc.isoformat()
        pdate_s = (calc - timedelta(days=2)).isoformat()
        vto_s = (calc + timedelta(days=10)).isoformat()

        files = {
            "products.csv": "sku_code,name,category,unit,retail_price\nSKU-1,Товар Б,Категория,шт,200.00",
            "sales.csv": _make_daily_sales(calc, [("SKU-1", 5)], days=30),
            "stocks.csv": f"snapshot_date,sku_code,available_qty\n{calc_s},SKU-1,15",
            "suppliers.csv": (
                "supplier_code,name,lead_time_days\n"
                "SUP-A,Поставщик А,1\n"
                "SUP-B,Поставщик Б,2"
            ),
            "supplier_offers.csv": (
                "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
                f"SUP-A,SKU-1,100.00,12,{pdate_s},{vto_s}\n"
                f"SUP-B,SKU-1,110.00,1,{pdate_s},{vto_s}"
            ),
        }

        result = run_plan(files, calc_date=calc, history_days=30, coverage_period=3, budget=100000.0)
        item = result.items_by_sku["SKU-1"]

        self.assertAlmostEqual(item.coverage_days or 0.0, 3.0, places=6)
        self.assertEqual(item.supplier_code, "SUP-B")
        self.assertFalse(item.has_deficit_risk)
        self.assertAlmostEqual(item.projected_stock, 5.0, places=6)
        self.assertAlmostEqual(item.raw_need, 10.0, places=6)
        self.assertEqual(item.order_qty, 10)
        self.assertAlmostEqual(item.order_cost, 1100.0, places=2)
        self.assertAlmostEqual(item.rounding_overage, 0.0, places=6)

        sup_a = next(e for e in item.active_offers if e.offer.supplier_code == "SUP-A")
        self.assertEqual(sup_a.order_qty, 12)
        self.assertAlmostEqual(sup_a.order_cost, 1200.0, places=2)
        self.assertAlmostEqual(sup_a.rounding_overage, 7.0, places=6)


if __name__ == "__main__":
    unittest.main()
