"""Распределение ограниченного бюджета, ручные корректировки и расчёт сводки."""

from __future__ import annotations

import math
from typing import Any

from ..models import (
    EPSILON,
    MVP_ASSUMPTIONS,
    Dataset,
    EvaluatedOffer,
    ManualOverride,
    PlanItem,
    PlanParams,
    PlanResult,
    PlanSummary,
    PlanTimings,
    WarningMessage,
)
from .demand import collect_dataset_demand_warnings, compute_sku_demand
from .prices import build_price_index
from .suppliers import select_supplier_for_sku


def _compute_margin_pct(retail_price: float, unit_price: float | None) -> float | None:
    """Вычисляет справочную валовую маржу в процентах."""
    if unit_price is None or retail_price <= 0.0:
        return None
    return ((retail_price - unit_price) / retail_price) * 100.0


def _compute_post_delivery_coverage(
    projected_stock: float,
    planned_qty: int,
    avg_daily_sales: float,
) -> float | None:
    """Вычисляет прогнозируемую обеспеченность товаром после поставки в днях."""
    if avg_daily_sales <= 0.0:
        return None
    return (projected_stock + planned_qty) / avg_daily_sales


def _refresh_item_status_and_formula(item: PlanItem, params: PlanParams) -> None:
    """Обновляет статус, флаги и подробную расшифровку формулы для строки плана."""
    if not item.is_active:
        item.status = "inactive"
        item.status_label = "Неактивен"
        item.is_unmet_budget = False
    elif item.is_no_supplier:
        item.status = "no_supplier"
        item.status_label = "Нет поставщика"
        item.is_unmet_budget = False
    elif item.avg_daily_sales <= 0.0:
        if item.available_qty > 0.0:
            item.status = "no_sales_overstock"
            item.status_label = "Неликвид (без продаж)"
        else:
            item.status = "no_sales"
            item.status_label = "Нет продаж"
        item.is_unmet_budget = item.planned_qty == 0 and item.order_qty > 0
    else:
        item.is_unmet_budget = item.unmet_qty > 0
        if item.order_qty == 0 and item.planned_qty == 0:
            if item.is_overstock:
                item.status = "overstock"
                item.status_label = "Избыточный запас"
            else:
                item.status = "no_order_needed"
                item.status_label = "Заказ не требуется"
        elif item.unmet_qty > 0 and item.planned_qty == 0:
            item.status = "unmet_budget"
            item.status_label = "Не обеспечено бюджетом"
        elif item.unmet_qty > 0 and item.planned_qty > 0:
            item.status = "partial_budget"
            item.status_label = "Частично в бюджете"
        elif item.has_deficit_risk:
            item.status = "deficit_risk"
            item.status_label = "Риск дефицита"
        else:
            item.status = "ordered"
            item.status_label = "К заказу"

    item.formula_breakdown = {
        "calc_date": params.calc_date.isoformat(),
        "history_days": params.history_days,
        "coverage_period": params.coverage_period,
        "sales_in_window": item.sales_in_window,
        "availability_days": item.availability_days,
        "avg_daily_sales": item.avg_daily_sales,
        "available_qty": item.available_qty,
        "coverage_days": item.coverage_days,
        "supplier_code": item.supplier_code,
        "lead_time_days": item.lead_time_days,
        "unit_price": item.unit_price,
        "pack_multiple": item.pack_multiple,
        "projected_stock": item.projected_stock,
        "raw_need": item.raw_need,
        "lost_sales_qty": item.lost_sales_qty,
        "deficit_days": item.deficit_days,
        "order_qty": item.order_qty,
        "order_cost": item.order_cost,
        "rounding_overage": item.rounding_overage,
        "planned_qty": item.planned_qty,
        "planned_cost": item.planned_cost,
        "unmet_qty": item.unmet_qty,
        "unmet_cost": item.unmet_cost,
        "post_delivery_coverage": item.post_delivery_coverage,
    }


def _recompute_summary(result: PlanResult, dataset: Dataset) -> PlanSummary:
    """Пересчитывает агрегированную сводку и предупреждения по текущему состоянию плана."""
    params = result.params
    items = result.items

    total_skus = len(items)
    active_skus = 0
    inactive_skus = 0
    deficit_risk_skus = 0
    overstock_skus = 0
    no_sales_skus = 0
    no_supplier_skus = 0
    ordered_skus = 0
    unmet_budget_skus = 0
    manual_edited_skus = 0

    total_need_cost = 0.0
    total_planned_cost = 0.0
    total_unmet_qty = 0
    total_unmet_cost = 0.0

    baseline_matched_skus = 0
    baseline_total_ordered_skus = 0
    baseline_basket_cost_acc = 0.0
    matched_planned_cost_acc = 0.0

    all_warnings: list[WarningMessage] = []
    all_warnings.extend(dataset.load_warnings)
    all_warnings.extend(collect_dataset_demand_warnings(dataset, params))

    for item in items:
        if not item.is_active:
            inactive_skus += 1
            continue
        active_skus += 1

        if item.has_deficit_risk:
            deficit_risk_skus += 1
        if item.is_overstock:
            overstock_skus += 1
        if item.avg_daily_sales <= 0.0:
            no_sales_skus += 1
        if item.is_no_supplier:
            no_supplier_skus += 1
        if item.planned_qty > 0:
            ordered_skus += 1
            if dataset.has_baseline_prices:
                baseline_total_ordered_skus += 1
                bp = dataset.baseline_prices.get(item.sku_code)
                if bp is not None:
                    baseline_matched_skus += 1
                    baseline_basket_cost_acc += item.planned_qty * bp.baseline_price
                    matched_planned_cost_acc += item.planned_cost
        if item.unmet_qty > 0:
            unmet_budget_skus += 1
        if item.is_manual:
            manual_edited_skus += 1

        total_need_cost += item.order_cost
        total_planned_cost += item.planned_cost
        total_unmet_qty += item.unmet_qty
        total_unmet_cost += item.unmet_cost

        all_warnings.extend(item.warnings)

    remaining_budget = params.budget - total_planned_cost
    budget_exceeded = total_planned_cost > (params.budget + EPSILON)
    budget_overrun_amount = max(0.0, total_planned_cost - params.budget) if budget_exceeded else 0.0

    if budget_exceeded:
        all_warnings.append(
            WarningMessage(
                code="budget_exceeded",
                level="budget",
                message=(
                    f"Превышен бюджет закупки на {budget_overrun_amount:,.2f} ₸ "
                    f"(план {total_planned_cost:,.2f} ₸ при бюджете {params.budget:,.2f} ₸)."
                ).replace(",", " "),
            )
        )

    if dataset.has_baseline_prices and baseline_matched_skus > 0:
        baseline_basket_cost: float | None = baseline_basket_cost_acc
        matched_planned_cost: float | None = matched_planned_cost_acc
        basket_diff: float | None = baseline_basket_cost_acc - matched_planned_cost_acc
        if baseline_matched_skus < baseline_total_ordered_skus:
            all_warnings.append(
                WarningMessage(
                    code="partial_baseline_coverage",
                    level="dataset",
                    message=(
                        f"Базовые цены найдены для {baseline_matched_skus} из "
                        f"{baseline_total_ordered_skus} заказанных позиций; разница стоимости одинаковой "
                        f"корзины рассчитана по сопоставимой части."
                    ),
                )
            )
    else:
        baseline_basket_cost = None
        matched_planned_cost = None
        basket_diff = None

    return PlanSummary(
        calc_date=params.calc_date,
        total_skus=total_skus,
        active_skus=active_skus,
        inactive_skus=inactive_skus,
        deficit_risk_skus=deficit_risk_skus,
        overstock_skus=overstock_skus,
        no_sales_skus=no_sales_skus,
        no_supplier_skus=no_supplier_skus,
        ordered_skus=ordered_skus,
        unmet_budget_skus=unmet_budget_skus,
        manual_edited_skus=manual_edited_skus,
        budget=params.budget,
        total_need_cost=total_need_cost,
        total_planned_cost=total_planned_cost,
        remaining_budget=remaining_budget,
        budget_exceeded=budget_exceeded,
        budget_overrun_amount=budget_overrun_amount,
        total_unmet_qty=total_unmet_qty,
        total_unmet_cost=total_unmet_cost,
        baseline_matched_skus=baseline_matched_skus,
        baseline_total_ordered_skus=baseline_total_ordered_skus,
        baseline_basket_cost=baseline_basket_cost,
        matched_planned_cost=matched_planned_cost,
        basket_diff=basket_diff,
        warnings=all_warnings,
        assumptions=MVP_ASSUMPTIONS,
    )


def _apply_evaluated_offer_to_item(item: PlanItem, eval_offer: EvaluatedOffer) -> None:
    """Переносит параметры выбранного предложения в поля строки плана."""
    item.supplier_code = eval_offer.offer.supplier_code
    item.supplier_name = eval_offer.supplier_name
    item.lead_time_days = eval_offer.lead_time_days
    item.unit_price = eval_offer.offer.unit_price
    item.pack_multiple = eval_offer.offer.pack_multiple
    item.price_date = eval_offer.offer.price_date
    item.projected_stock = eval_offer.projected_stock
    item.raw_need = eval_offer.raw_need
    item.lost_sales_qty = eval_offer.lost_sales_qty
    item.deficit_days = eval_offer.deficit_days
    item.is_timely = eval_offer.is_timely
    item.order_qty = eval_offer.order_qty
    item.order_cost = eval_offer.order_cost
    item.rounding_overage = eval_offer.rounding_overage
    item.price_analysis = eval_offer.price_analysis
    item.daily_gross_profit = item.avg_daily_sales * (item.retail_price - eval_offer.offer.unit_price)
    item.gross_margin_pct = _compute_margin_pct(item.retail_price, eval_offer.offer.unit_price)


def build_plan(
    dataset: Dataset,
    params: PlanParams,
    previous_overrides: dict[str, ManualOverride] | None = None,
) -> PlanResult:
    """Выполняет полный расчёт плана закупок и распределение бюджета по приоритетам."""
    price_index = build_price_index(dataset, params.calc_date)
    items: list[PlanItem] = []
    items_by_sku: dict[str, PlanItem] = {}

    for sku_code in sorted(dataset.products):
        product = dataset.products[sku_code]
        demand = compute_sku_demand(product, dataset, params)
        selection = select_supplier_for_sku(product, demand, dataset, params, price_index)

        bp = dataset.baseline_prices.get(sku_code)
        item = PlanItem(
            sku_code=product.sku_code,
            name=product.name,
            category=product.category,
            unit=product.unit,
            retail_price=product.retail_price,
            is_active=product.is_active,
            available_qty=demand.available_qty,
            avg_daily_sales=demand.avg_daily_sales,
            availability_days=demand.availability_days,
            sales_in_window=demand.sales_in_window,
            coverage_days=demand.coverage_days,
            stock_status=demand.stock_status,
            has_deficit_risk=selection.has_deficit_risk,
            is_overstock=demand.is_overstock,
            is_no_supplier=selection.is_no_supplier,
            baseline_price=bp.baseline_price if bp is not None else None,
            recommendation_reason=selection.recommendation_reason,
            warnings=[*demand.warnings, *selection.warnings],
            active_offers=selection.active_offers,
            excluded_offers=selection.excluded_offers,
        )

        if selection.selected_offer is not None:
            _apply_evaluated_offer_to_item(item, selection.selected_offer)
            item.post_delivery_coverage = _compute_post_delivery_coverage(
                item.projected_stock, 0, item.avg_daily_sales
            )

        items.append(item)
        items_by_sku[sku_code] = item

    # Приоритетное распределение бюджета по п. 5.7 ТЗ
    budget_candidates = [
        item
        for item in items
        if item.is_active and item.supplier_code is not None and item.order_qty > 0
    ]
    budget_candidates.sort(
        key=lambda it: (
            round(it.coverage_days if it.coverage_days is not None else 0.0, 6),
            -round(it.daily_gross_profit, 6),
            it.sku_code,
        )
    )

    remaining_budget = params.budget
    for rank, item in enumerate(budget_candidates, start=1):
        item.priority_rank = rank
        assert item.pack_multiple is not None and item.unit_price is not None
        pack_cost = item.pack_multiple * item.unit_price
        max_packs = int(math.floor((remaining_budget / pack_cost) + EPSILON)) if pack_cost > 0.0 else 0
        if max_packs < 0:
            max_packs = 0
        planned_qty = min(item.order_qty, max_packs * item.pack_multiple)
        planned_cost = planned_qty * item.unit_price
        remaining_budget = max(0.0, remaining_budget - planned_cost)

        item.planned_qty = planned_qty
        item.planned_cost = planned_cost
        item.unmet_qty = item.order_qty - planned_qty
        item.unmet_cost = item.unmet_qty * item.unit_price
        item.post_delivery_coverage = _compute_post_delivery_coverage(
            item.projected_stock, item.planned_qty, item.avg_daily_sales
        )

    for item in items:
        _refresh_item_status_and_formula(item, params)

    result = PlanResult(
        params=params,
        items=items,
        items_by_sku=items_by_sku,
        summary=PlanSummary(
            calc_date=params.calc_date,
            total_skus=0,
            active_skus=0,
            inactive_skus=0,
            deficit_risk_skus=0,
            overstock_skus=0,
            no_sales_skus=0,
            no_supplier_skus=0,
            ordered_skus=0,
            unmet_budget_skus=0,
            manual_edited_skus=0,
            budget=params.budget,
            total_need_cost=0.0,
            total_planned_cost=0.0,
            remaining_budget=params.budget,
            budget_exceeded=False,
            budget_overrun_amount=0.0,
            total_unmet_qty=0,
            total_unmet_cost=0.0,
            baseline_matched_skus=0,
            baseline_total_ordered_skus=0,
            baseline_basket_cost=None,
            matched_planned_cost=None,
            basket_diff=None,
        ),
        manual_overrides={},
        timings=PlanTimings(),
    )

    dropped_warnings: list[WarningMessage] = []
    if params.preserve_manual_edits and previous_overrides:
        for sku_code, ov in previous_overrides.items():
            item = items_by_sku.get(sku_code)
            if item is None or not item.is_active:
                dropped_warnings.append(
                    WarningMessage(
                        code="manual_edit_dropped",
                        level="manual",
                        sku_code=sku_code,
                        message=f"Ручная правка по '{sku_code}' сброшена: товар отсутствует или неактивен.",
                    )
                )
                continue
            try:
                apply_manual_override(
                    result,
                    dataset,
                    sku_code,
                    supplier_code=ov.supplier_code,
                    planned_qty=ov.planned_qty,
                )
            except ValueError as exc:
                dropped_warnings.append(
                    WarningMessage(
                        code="manual_edit_dropped",
                        level="manual",
                        sku_code=sku_code,
                        message=f"Ручная правка по '{sku_code}' сброшена при пересчёте: {exc}",
                    )
                )

    result.summary = _recompute_summary(result, dataset)
    if dropped_warnings:
        result.summary.warnings.extend(dropped_warnings)
    return result


def apply_manual_override(
    result: PlanResult,
    dataset: Dataset,
    sku_code: str,
    *,
    supplier_code: str | None = None,
    planned_qty: int | None = None,
) -> tuple[PlanItem, PlanSummary]:
    """Применяет локальную ручную правку поставщика и/или количества без изменения других строк."""
    item = result.items_by_sku.get(sku_code)
    if item is None:
        raise ValueError(f"Товар '{sku_code}' не найден в текущем плане.")
    if not item.is_active:
        raise ValueError(f"Товар '{sku_code}' неактивен и не может быть изменён.")
    if supplier_code is None and planned_qty is None:
        raise ValueError("Необходимо указать supplier_code и/или planned_qty для ручной правки.")

    if planned_qty is not None:
        if isinstance(planned_qty, bool) or not isinstance(planned_qty, int) or planned_qty < 0:
            raise ValueError("Количество planned_qty должно быть целым неотрицательным числом.")

    target_eval: EvaluatedOffer | None = None
    if supplier_code is not None:
        for candidate in item.active_offers:
            if candidate.offer.supplier_code == supplier_code:
                target_eval = candidate
                break
        if target_eval is None:
            raise ValueError(
                f"Поставщик '{supplier_code}' не имеет актуального предложения по '{sku_code}' на дату {result.params.calc_date}."
            )

    # Проверяем допустимость количества перед мутацией состояния строки
    effective_pack = target_eval.offer.pack_multiple if target_eval is not None else item.pack_multiple
    if planned_qty is not None:
        if effective_pack is None or (item.supplier_code is None and target_eval is None):
            raise ValueError(f"Для товара '{sku_code}' нет выбранного поставщика.")
        if planned_qty % effective_pack != 0:
            raise ValueError(
                f"Количество {planned_qty} не кратно упаковке выбранного поставщика (pack_multiple = {effective_pack})."
            )

    # Применяем смену поставщика (если задана)
    if target_eval is not None:
        _apply_evaluated_offer_to_item(item, target_eval)
        item.is_no_supplier = False
        # Пересчитываем признак риска дефицита для выбранного вручную поставщика
        item.has_deficit_risk = (
            item.avg_daily_sales > 0.0 and not target_eval.is_timely
        )
        # Обновляем предупреждения по SKU: убираем старый inevitable_deficit, при необходимости добавляем новый
        item.warnings = [w for w in item.warnings if w.code != "inevitable_deficit"]
        if item.has_deficit_risk:
            item.warnings.append(
                WarningMessage(
                    code="inevitable_deficit",
                    level="sku",
                    sku_code=item.sku_code,
                    message=(
                        f"Неизбежный дефицит по '{item.name}' ({item.sku_code}) у выбранного поставщика "
                        f"{target_eval.supplier_name}: доставка {target_eval.lead_time_days} дн. при покрытии "
                        f"{item.coverage_days:.2f} дн. (дефицит {target_eval.deficit_days:.2f} дн., "
                        f"возможные потерянные продажи {target_eval.lost_sales_qty:.2f} {item.unit})."
                    ),
                )
            )
        if planned_qty is None:
            planned_qty = target_eval.order_qty

    assert planned_qty is not None
    assert item.unit_price is not None

    item.planned_qty = planned_qty
    item.planned_cost = planned_qty * item.unit_price
    item.unmet_qty = max(0, item.order_qty - planned_qty)
    item.unmet_cost = item.unmet_qty * item.unit_price
    item.post_delivery_coverage = _compute_post_delivery_coverage(
        item.projected_stock, item.planned_qty, item.avg_daily_sales
    )
    item.is_manual = True
    item.recommendation_reason = (
        f"Изменено вручную: поставщик {item.supplier_name} ({item.supplier_code}), "
        f"утверждено {item.planned_qty} {item.unit} на {item.planned_cost:.2f} ₸."
    )

    _refresh_item_status_and_formula(item, result.params)
    result.manual_overrides[sku_code] = ManualOverride(
        sku_code=sku_code,
        supplier_code=item.supplier_code,
        planned_qty=item.planned_qty,
    )
    result.summary = _recompute_summary(result, dataset)
    return item, result.summary
