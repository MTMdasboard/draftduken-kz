"""Модульные тесты расчётного ядра, verify_20, ручных правок и SessionStore."""

from __future__ import annotations

import unittest
from datetime import date, timedelta

from smartzakup import (
    InMemorySessionStore,
    PlanParams,
    apply_manual_override,
    load_dataset,
    recalculate_plan,
    run_plan,
)
from smartzakup.demo_generator import generate_preset
from smartzakup.engine.prices import build_price_analysis_rows


def _minimal_dataset_files(
    *,
    products: str,
    sales: str,
    stocks: str,
    suppliers: str,
    offers: str,
    daily_stocks: str | None = None,
    baseline_prices: str | None = None,
    purchase_invoices: str | None = None,
) -> dict[str, str]:
    files = {
        "products.csv": products,
        "sales.csv": sales,
        "stocks.csv": stocks,
        "suppliers.csv": suppliers,
        "supplier_offers.csv": offers,
    }
    if daily_stocks is not None:
        files["daily_stocks.csv"] = daily_stocks
    if baseline_prices is not None:
        files["baseline_prices.csv"] = baseline_prices
    if purchase_invoices is not None:
        files["purchase_invoices.csv"] = purchase_invoices
    return files


class EngineTestCase(unittest.TestCase):
    """Тесты формул спроса, цен, поставщиков, бюджета, ручных правок и сессий."""

    def test_daily_stocks_availability_and_zero_availability(self) -> None:
        calc = date(2026, 11, 30)
        calc_s = calc.isoformat()
        pdate_s = "2026-11-25"
        vto_s = "2026-12-10"

        # SKU-1: 10 дней в наличии, продажи по 6 шт/дн = 60 шт => avg = 6.0
        # SKU-2: 0 дней в наличии (все 30 дней available_qty = 0 и продаж 0) => avg = 0 + warning
        sales_rows = ["date,sku_code,qty_sold"]
        daily_rows = ["date,sku_code,available_qty"]
        for offset in range(30, 0, -1):
            dt_s = (calc - timedelta(days=offset)).isoformat()
            if offset <= 10:
                sales_rows.append(f"{dt_s},SKU-1,6")
                daily_rows.append(f"{dt_s},SKU-1,12")
            else:
                daily_rows.append(f"{dt_s},SKU-1,0")
            daily_rows.append(f"{dt_s},SKU-2,0")

        files = _minimal_dataset_files(
            products=(
                "sku_code,name,category,unit,retail_price\n"
                "SKU-1,Товар 1,Кат,шт,300\n"
                "SKU-2,Товар 2,Кат,шт,300"
            ),
            sales="\n".join(sales_rows),
            stocks=f"snapshot_date,sku_code,available_qty\n{calc_s},SKU-1,12\n{calc_s},SKU-2,0",
            suppliers="supplier_code,name,lead_time_days\nSUP-1,Поставщик 1,1",
            offers=(
                "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
                f"SUP-1,SKU-1,200,1,{pdate_s},{vto_s}\n"
                f"SUP-1,SKU-2,200,1,{pdate_s},{vto_s}"
            ),
            daily_stocks="\n".join(daily_rows),
        )

        res = run_plan(files, calc_date=calc, history_days=30, coverage_period=4, budget=50000.0)
        sku1 = res.items_by_sku["SKU-1"]
        sku2 = res.items_by_sku["SKU-2"]

        self.assertEqual(sku1.availability_days, 10)
        self.assertAlmostEqual(sku1.avg_daily_sales, 6.0, places=6)
        self.assertAlmostEqual(sku1.coverage_days or 0.0, 2.0, places=6)

        self.assertEqual(sku2.availability_days, 0)
        self.assertAlmostEqual(sku2.avg_daily_sales, 0.0, places=6)
        self.assertEqual(sku2.order_qty, 0)
        self.assertTrue(any(w.code == "no_availability_in_window" for w in sku2.warnings))

    def test_epsilon_tolerance_and_tie_breakers(self) -> None:
        calc = date(2026, 11, 30)
        calc_s = calc.isoformat()

        # Проверка 1e-9 в ceil(raw_need / M):
        # Пусть history_days=30, продажи суммарно 90 шт => avg = 3.0, stock = 1.0 - 1e-10?
        # Сделаем проще: avg = 10/3 (100 шт за 30 дней), lead = 1, coverage = 4, stock = 0:
        # raw_need = (10/3) * 4 = 40/3 = 13.3333... Не кратно 12.
        # Возьмём history_days=3, продажи 10, 10, 10 -> avg=10; нет, возьмём history_days=3,
        # продажи 4, 4, 4 -> avg=4, stock=0 -> raw_need=12 при C=3.
        # Возьмём history_days=3, продажи 1, 1, 1 -> avg=1; нет, для плавающей точки:
        # history_days=7, продажи = 28 -> avg = 4.0. А для неточности float:
        # 0.1 * 3 = 0.30000000000000004! Если продажи за 10 дней = 3 (0.3/день):
        # при C=4, lead=1, stock=12.3 -> projected=12.0, raw_need = 0.3*4 - (12.3-0.3)?
        # Проще: history_days=30, продажи суммарно 9 => avg = 0.3, stock = 12.3 (ост. после L=1 -> 12.0),
        # при C=4: raw_need = 0.3*4 - 12.0 не сработает. Возьмём history_days=3, продажи 100 шт (за 1 день) ->
        # avg = 100/3 = 33.333333333333336, L=0, C=3 => avg * 3 = 100.00000000000001!
        # При M=10: raw_need / 10 = 10.000000000000002 -> без 1e-9 ceil дал бы 11 (110 шт), с 1e-9 даст 10 (100 шт)!
        files = _minimal_dataset_files(
            products=(
                "sku_code,name,category,unit,retail_price\n"
                "SKU-EPS,Товар Эпсилон,Кат,шт,200\n"
                "SKU-B,Товар Б,Кат,шт,300\n"
                "SKU-A,Товар А,Кат,шт,300"
            ),
            sales=(
                "date,sku_code,qty_sold\n"
                "2026-11-27,SKU-EPS,100\n"
                "2026-11-27,SKU-A,30\n"
                "2026-11-27,SKU-B,30"
            ),
            stocks=(
                "snapshot_date,sku_code,available_qty\n"
                f"{calc_s},SKU-EPS,0\n"
                f"{calc_s},SKU-A,20\n"
                f"{calc_s},SKU-B,20"
            ),
            suppliers="supplier_code,name,lead_time_days\nSUP-1,Поставщик 1,0",
            offers=(
                "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
                "SUP-1,SKU-EPS,100,10,2026-11-25,2026-12-10\n"
                "SUP-1,SKU-A,200,1,2026-11-25,2026-12-10\n"
                "SUP-1,SKU-B,200,1,2026-11-25,2026-12-10"
            ),
        )
        # Для SKU-EPS при C=3, M=10: order_qty должен быть 100, а не 110!
        res_eps = run_plan(files, calc_date=calc, history_days=3, coverage_period=3, budget=10000.0)
        self.assertEqual(res_eps.items_by_sku["SKU-EPS"].order_qty, 100)

        # Проверка floor((remaining_budget / pack_cost) + 1e-9) и тай-брейкера sku_code:
        # Оставим бюджет так, чтобы после SKU-EPS (10000) осталось 1999.9999999999
        # При равных coverage_days=2.0 и равной daily_gross_profit у SKU-A и SKU-B первым идёт SKU-A!
        # SKU-A: avg=10, C=3, stock=20 -> raw_need=10 -> cost=2000. SKU-B тоже cost=2000.
        # Бюджет: 10000 + 2000 - 1e-11 = 11999.99999999999 => на SKU-A должно хватить полной упаковки (order_qty=10)!
        res_budget = run_plan(
            files,
            calc_date=calc,
            history_days=3,
            coverage_period=3,
            budget=10000.0 + 2000.0 - 1e-11,
        )
        self.assertEqual(res_budget.items_by_sku["SKU-EPS"].planned_qty, 100)
        self.assertEqual(res_budget.items_by_sku["SKU-A"].planned_qty, 10)
        self.assertEqual(res_budget.items_by_sku["SKU-B"].planned_qty, 0)
        self.assertTrue(any(w.code == "incomplete_history" for w in res_budget.summary.warnings) is False)

    def test_incomplete_history_warning_and_extra_offer_files_and_invoices(self) -> None:
        calc = date(2026, 11, 30)
        files = _minimal_dataset_files(
            products="sku_code,name,category,unit,retail_price\nSKU-1,Товар,Кат,шт,400",
            sales="date,sku_code,qty_sold\n2026-11-25,SKU-1,30",
            stocks="snapshot_date,sku_code,available_qty\n2026-11-30,SKU-1,2",
            suppliers="supplier_code,name,lead_time_days\nSUP-1,Пост 1,1\nSUP-2,Пост 2,1",
            offers=(
                "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
                "SUP-1,SKU-1,220,1,2026-11-25,2026-12-10\n"
                "SUP-2,SKU-1,250,1,2026-11-25,2026-12-10"
            ),
            purchase_invoices=(
                "invoice_date,supplier_code,sku_code,unit_price,qty,invoice_no\n"
                "2026-11-20,SUP-1,SKU-1,200,10,НКЛ-1\n"
                "2026-12-05,SUP-1,SKU-1,999,10,НКЛ-БУДУЩАЯ"
            ),
        )
        extra_offers = {
            "supplier_offers_old.csv": (
                "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
                "SUP-1,SKU-1,200,1,2026-11-10,2026-12-10"
            )
        }
        res = run_plan(
            files,
            calc_date=calc,
            history_days=30,
            coverage_period=4,
            budget=10000.0,
            extra_offer_files=extra_offers,
        )

        self.assertTrue(any(w.code == "incomplete_history" for w in res.summary.warnings))
        item = res.items_by_sku["SKU-1"]
        self.assertEqual(item.supplier_code, "SUP-1")
        pa = item.price_analysis
        self.assertIsNotNone(pa)
        assert pa is not None
        # Рост прайса 200 -> 220 (+20 ₸, +10%)
        self.assertIsNotNone(pa.vs_prev_offer)
        assert pa.vs_prev_offer is not None
        self.assertAlmostEqual(pa.vs_prev_offer.delta_amount, 20.0, places=2)
        self.assertAlmostEqual(pa.vs_prev_offer.delta_pct, 10.0, places=2)
        # Последняя накладная с датой <= calc_date — от 2026-11-20 (200 ₸), будущая 2026-12-05 игнорируется
        self.assertIsNotNone(pa.vs_last_invoice)
        assert pa.vs_last_invoice is not None
        self.assertAlmostEqual(pa.vs_last_invoice.base_price, 200.0, places=2)
        self.assertAlmostEqual(pa.vs_last_invoice.delta_amount, 20.0, places=2)
        # Сравнение с лучшим другим поставщиком (250 ₸ => -30 ₸, -12%)
        self.assertIsNotNone(pa.vs_best_other_supplier)
        assert pa.vs_best_other_supplier is not None
        self.assertAlmostEqual(pa.vs_best_other_supplier.delta_amount, -30.0, places=2)
        self.assertAlmostEqual(pa.vs_best_other_supplier.delta_pct, -12.0, places=2)

        pa_rows = build_price_analysis_rows(res)
        self.assertEqual(len(pa_rows), 2)

    def test_verify_20_all_12_edge_scenarios(self) -> None:
        info, files = generate_preset("verify_20")
        res = run_plan(
            files,
            calc_date=info.calc_date,
            history_days=info.history_days,
            coverage_period=info.coverage_period,
            budget=info.default_budget,
            dataset_name=info.name,
        )

        # 1. Неизбежный дефицит до поставки -> выбран SUP-01 (L=1), несмотря на цену 115 > 100
        s1 = res.items_by_sku["SKU-001"]
        self.assertEqual(s1.supplier_code, "SUP-01")
        self.assertTrue(s1.has_deficit_risk)
        self.assertAlmostEqual(s1.deficit_days, 0.5, places=6)
        self.assertAlmostEqual(s1.lost_sales_qty, 5.0, places=6)

        # 2. Кратность 12 vs 1 при своевременной поставке -> выбран SUP-02 (1100 < 1200)
        s2 = res.items_by_sku["SKU-002"]
        self.assertEqual(s2.supplier_code, "SUP-02")
        self.assertEqual(s2.order_qty, 10)
        self.assertAlmostEqual(s2.order_cost, 1100.0, places=2)

        # 3. Равное покрытие (2 дн.), сортировка по убыванию daily_gross_profit: SKU-004 раньше SKU-003
        s3 = res.items_by_sku["SKU-003"]
        s4 = res.items_by_sku["SKU-004"]
        self.assertAlmostEqual(s3.coverage_days or 0.0, 2.0, places=6)
        self.assertAlmostEqual(s4.coverage_days or 0.0, 2.0, places=6)
        self.assertIsNotNone(s4.priority_rank)
        self.assertIsNotNone(s3.priority_rank)
        assert s4.priority_rank is not None and s3.priority_rank is not None
        self.assertLess(s4.priority_rank, s3.priority_rank)

        # 4. Нулевые продажи
        s5 = res.items_by_sku["SKU-005"]
        self.assertEqual(s5.status, "no_sales")
        self.assertEqual(s5.order_qty, 0)

        # 5. Обнуление остатка в части окна daily_stocks -> 15 дней доступности => avg=6.0
        s6 = res.items_by_sku["SKU-006"]
        self.assertEqual(s6.availability_days, 15)
        self.assertAlmostEqual(s6.avg_daily_sales, 6.0, places=6)

        # 6. Просроченный прайс SUP-01 исключён -> выбран SUP-02
        s7 = res.items_by_sku["SKU-007"]
        self.assertEqual(s7.supplier_code, "SUP-02")
        self.assertTrue(any(e.offer.supplier_code == "SUP-01" for e in s7.excluded_offers))

        # 7. in_stock = 0 у SUP-01 исключён -> выбран SUP-02
        s8 = res.items_by_sku["SKU-008"]
        self.assertEqual(s8.supplier_code, "SUP-02")
        self.assertTrue(any(e.offer.supplier_code == "SUP-01" for e in s8.excluded_offers))

        # 8. Нет актуальных предложений
        s9 = res.items_by_sku["SKU-009"]
        self.assertTrue(s9.is_no_supplier)
        self.assertEqual(s9.status, "no_supplier")
        self.assertIsNone(s9.supplier_code)

        # 9. Подорожание у самого дешёвого (остаётся выбранным)
        s10 = res.items_by_sku["SKU-010"]
        self.assertEqual(s10.supplier_code, "SUP-01")
        assert s10.price_analysis is not None and s10.price_analysis.vs_prev_offer is not None
        self.assertGreater(s10.price_analysis.vs_prev_offer.delta_amount, 0.0)

        # 10. Удешевление по новому прайсу и к накладной
        s11 = res.items_by_sku["SKU-011"]
        self.assertEqual(s11.supplier_code, "SUP-01")
        assert s11.price_analysis is not None
        assert s11.price_analysis.vs_prev_offer is not None
        assert s11.price_analysis.vs_last_invoice is not None
        self.assertLess(s11.price_analysis.vs_prev_offer.delta_amount, 0.0)
        self.assertLess(s11.price_analysis.vs_last_invoice.delta_amount, 0.0)

        # 11. Избыточный запас
        s12 = res.items_by_sku["SKU-012"]
        self.assertTrue(s12.is_overstock)
        self.assertEqual(s12.status, "overstock")
        self.assertEqual(s12.order_qty, 0)

        # 12. Неактивный SKU и неликвид без продаж
        s13 = res.items_by_sku["SKU-013"]
        self.assertFalse(s13.is_active)
        self.assertEqual(s13.status, "inactive")
        s14 = res.items_by_sku["SKU-014"]
        self.assertEqual(s14.status, "no_sales_overstock")
        self.assertTrue(s14.is_overstock)

    def test_demo_300_loads_and_calculates_cleanly(self) -> None:
        info, files = generate_preset("demo_300")
        res = run_plan(
            files,
            calc_date=info.calc_date,
            history_days=info.history_days,
            coverage_period=info.coverage_period,
            budget=info.default_budget,
            dataset_name=info.name,
        )
        self.assertEqual(res.summary.total_skus, 300)
        self.assertGreater(res.summary.ordered_skus, 0)
        self.assertLessEqual(res.summary.total_planned_cost, info.default_budget + 1e-6)

    def test_zero_budget_and_zero_raw_need_among_timely(self) -> None:
        calc = date(2026, 11, 30)
        files = _minimal_dataset_files(
            products=(
                "sku_code,name,category,unit,retail_price\n"
                "SKU-1,Товар 1,Кат,шт,300\n"
                "SKU-2,Товар 2,Кат,шт,300"
            ),
            sales=(
                "date,sku_code,qty_sold\n"
                "2026-11-29,SKU-1,30\n"
                "2026-11-29,SKU-2,30"
            ),
            # SKU-1: avg=1, stock=5 -> при L=1, C=4 (L+C=5) raw_need=0; при L=2, C=4 raw_need=1.
            # По п. 5.5.3 раз есть своевременное предложение с raw_need=0, заказ не требуется!
            stocks="snapshot_date,sku_code,available_qty\n2026-11-30,SKU-1,5\n2026-11-30,SKU-2,1",
            suppliers="supplier_code,name,lead_time_days\nSUP-1,Быстрый,1\nSUP-2,Медленный,2",
            offers=(
                "supplier_code,sku_code,unit_price,pack_multiple,price_date,valid_to\n"
                "SUP-1,SKU-1,200,1,2026-11-25,2026-12-10\n"
                "SUP-2,SKU-1,180,1,2026-11-25,2026-12-10\n"
                "SUP-1,SKU-2,200,1,2026-11-25,2026-12-10"
            ),
        )
        res = run_plan(files, calc_date=calc, history_days=30, coverage_period=4, budget=0.0)
        self.assertEqual(res.items_by_sku["SKU-1"].order_qty, 0)
        self.assertEqual(res.items_by_sku["SKU-1"].supplier_code, "SUP-1")
        self.assertEqual(res.items_by_sku["SKU-2"].order_qty, 4)
        self.assertEqual(res.items_by_sku["SKU-2"].planned_qty, 0)
        self.assertEqual(res.items_by_sku["SKU-2"].unmet_qty, 4)
        self.assertEqual(res.items_by_sku["SKU-2"].status, "unmet_budget")

    def test_manual_override_supplier_switch_pack_validation_and_budget_overrun(self) -> None:
        info, files = generate_preset("control_3")
        dataset = load_dataset(files, calc_date=info.calc_date)
        # Добавим второго поставщика с кратностью 6
        files2 = dict(files)
        files2["suppliers.csv"] = (
            files["suppliers.csv"] + "\nSUP-02,Степь Опт,2,0,0"
        )
        files2["supplier_offers.csv"] = (
            files["supplier_offers.csv"]
            + "\nSUP-02,SKU-001,195.00,6,2026-11-25,2026-11-25,2026-12-10,1,прайс"
        )
        ds2 = load_dataset(files2, calc_date=info.calc_date)
        res = run_plan(
            files2,
            calc_date=info.calc_date,
            history_days=30,
            coverage_period=4,
            budget=9000.0,
        )

        # Изначально на SKU-001 выбран SUP-01 (L=1, M=1, order=30, planned=15)
        # На SUP-02 (L=2, M=6): projected=0, raw_need=40 => new_order_qty=42
        # 1. Некратное количество при смене поставщика отклоняется
        with self.assertRaises(ValueError):
            apply_manual_override(res, ds2, "SKU-001", supplier_code="SUP-02", planned_qty=40)

        # 2. Смена поставщика без явного planned_qty выставляет planned_qty = new_order_qty (42),
        # остальные строки (Хлеб = 20) не перераспределяются, бюджет превышается с предупреждением
        bread_before = res.items_by_sku["SKU-002"].planned_qty
        item, summary = apply_manual_override(res, ds2, "SKU-001", supplier_code="SUP-02")
        self.assertEqual(item.supplier_code, "SUP-02")
        self.assertEqual(item.order_qty, 42)
        self.assertEqual(item.planned_qty, 42)
        self.assertAlmostEqual(item.planned_cost, 42 * 195.0, places=2)
        self.assertEqual(res.items_by_sku["SKU-002"].planned_qty, bread_before)
        self.assertTrue(summary.budget_exceeded)
        self.assertGreater(summary.budget_overrun_amount, 0.0)
        self.assertTrue(any(w.code == "budget_exceeded" for w in summary.warnings))

        # 3. Явное изменение количества без смены поставщика
        item, _ = apply_manual_override(res, ds2, "SKU-001", planned_qty=18)
        self.assertEqual(item.planned_qty, 18)
        self.assertEqual(item.unmet_qty, 42 - 18)
        self.assertAlmostEqual(item.post_delivery_coverage or 0.0, 18 / 10.0, places=6)

        # Проверка контрольного набора без лишних изменений
        self.assertIsNotNone(dataset)

    def test_recalculate_sales_after_calc_date_and_session_store(self) -> None:
        info, files = generate_preset("control_3")
        ds = load_dataset(files, calc_date=info.calc_date)
        store = InMemorySessionStore(max_sessions=2)

        params1 = PlanParams(calc_date=info.calc_date, history_days=30, coverage_period=4, budget=9000.0)
        rec = store.create_session(ds, params1, load_ms=5.0)
        store.apply_manual_override(rec.session_id, "SKU-001", planned_qty=20)

        # Сдвигаем calc_date назад (строки sales.csv с 2026-11-28..29 >= 2026-11-28 -> предупреждение)
        # и сохраняем совместимые ручные правки
        params2 = PlanParams(
            calc_date=date(2026, 11, 28),
            history_days=28,
            coverage_period=4,
            budget=9000.0,
            preserve_manual_edits=True,
        )
        rec2 = store.recalculate_session(rec.session_id, params2)
        self.assertTrue(any(w.code == "sales_after_calc_date" for w in rec2.result.summary.warnings))
        self.assertEqual(rec2.result.items_by_sku["SKU-001"].planned_qty, 20)
        self.assertTrue(rec2.result.items_by_sku["SKU-001"].is_manual)

        # Сдвигаем calc_date до даты, когда прайс (2026-11-25) ещё не действовал (2026-11-20) ->
        # ручная правка становится несовместимой и сбрасывается с предупреждением
        params3 = PlanParams(
            calc_date=date(2026, 11, 20),
            history_days=20,
            coverage_period=4,
            budget=9000.0,
            preserve_manual_edits=True,
        )
        rec3 = store.recalculate_session(rec.session_id, params3)
        self.assertTrue(any(w.code == "manual_edit_dropped" for w in rec3.result.summary.warnings))
        self.assertFalse(rec3.result.items_by_sku["SKU-001"].is_manual)

        # Проверка LRU-вытеснения в InMemorySessionStore (max_sessions=2)
        rec_b = store.create_session(ds, params1)
        rec_c = store.create_session(ds, params1)
        self.assertIsNone(store.get_session(rec.session_id))
        self.assertIsNotNone(store.get_session(rec_b.session_id))
        self.assertIsNotNone(store.get_session(rec_c.session_id))
        self.assertTrue(store.delete_session(rec_b.session_id))
        self.assertIsNotNone(recalculate_plan(ds, rec_c.result, params1))


if __name__ == "__main__":
    unittest.main()
