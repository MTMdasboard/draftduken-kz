"""Тест производительности и корректности полного цикла на наборе scale_5000."""

from __future__ import annotations

import time
import unittest

from smartzakup import PlanParams, load_dataset, recalculate_plan
from smartzakup.demo_generator import generate_preset
from smartzakup.engine.budget import build_plan
from smartzakup.engine.exporter import export_all_orders_zip


class Scale5000TestCase(unittest.TestCase):
    """Проверка масштабируемости на 5 000 SKU и 30 поставщиках."""

    def test_scale_5000_full_cycle(self) -> None:
        t0 = time.perf_counter()
        info, files = generate_preset("scale_5000")
        gen_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        dataset = load_dataset(files, calc_date=info.calc_date, dataset_name=info.name)
        load_ms = (time.perf_counter() - t1) * 1000.0

        t2 = time.perf_counter()
        params = PlanParams(
            calc_date=info.calc_date,
            history_days=info.history_days,
            coverage_period=info.coverage_period,
            budget=info.default_budget,
        )
        result = build_plan(dataset, params)
        calc_ms = (time.perf_counter() - t2) * 1000.0

        t3 = time.perf_counter()
        recalc = recalculate_plan(
            dataset,
            result,
            PlanParams(
                calc_date=info.calc_date,
                history_days=info.history_days,
                coverage_period=info.coverage_period,
                budget=info.default_budget * 0.5,
            ),
        )
        recalc_ms = (time.perf_counter() - t3) * 1000.0

        t4 = time.perf_counter()
        zip_name, zip_bytes = export_all_orders_zip(recalc)
        export_ms = (time.perf_counter() - t4) * 1000.0

        self.assertEqual(result.summary.total_skus, 5000)
        self.assertEqual(len(dataset.suppliers), 30)
        self.assertGreater(result.summary.ordered_skus, 0)
        self.assertLessEqual(result.summary.total_planned_cost, info.default_budget + 1e-6)
        self.assertLessEqual(recalc.summary.total_planned_cost, info.default_budget * 0.5 + 1e-6)
        self.assertTrue(zip_name.endswith(".zip"))
        self.assertGreater(len(zip_bytes), 0)

        # Разумный верхний порог для 5 000 SKU в одном потоке на чистом Python
        self.assertLess(load_ms, 10000.0)
        self.assertLess(calc_ms, 5000.0)
        self.assertLess(recalc_ms, 5000.0)
        self.assertLess(export_ms, 5000.0)
        self.assertGreater(gen_ms, 0.0)


if __name__ == "__main__":
    unittest.main()
