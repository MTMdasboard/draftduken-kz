"""Распределение ограниченного бюджета, ручные корректировки и расчёт сводки."""

from __future__ import annotations

import math
from typing import Any

from ..i18n import format_money_space, get_assumptions, get_status_label, t
from ..models import (
    EPSILON,
    Dataset,
    EvaluatedOffer,
    LocalizedValueError,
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


def _refresh_item_status_and_formula(item: PlanItem, params: PlanParams, *, lang: str = "ru") -> None:
    """Обновляет статус, флаги и подробную расшифровку формулы для строки плана."""
    if not item.is_active:
        item.status = "inactive"
        item.is_unmet_budget = False
    elif item.is_no_supplier:
        item.status = "no_supplier"
        item.is_unmet_budget = False
    elif item.avg_daily_sales <= 0.0:
        if item.available_qty > 0.0:
            item.status = "no_sales_overstock"
        else:
            item.status = "no_sales"
        item.is_unmet_budget = item.planned_qty == 0 and item.order_qty > 0
    else:
        item.is_unmet_budget = item.unmet_qty > 0
        if item.order_qty == 0 and item.planned_qty == 0:
            if item.is_overstock:
                item.status = "overstock"
            else:
                item.status = "no_order_needed"
        elif item.unmet_qty > 0 and item.planned_qty == 0:
            item.status = "unmet_budget"
        elif item.unmet_qty > 0 and item.planned_qty > 0:
            item.status = "partial_budget"
        elif item.has_deficit_risk:
            item.status = "deficit_risk"
        else:
            item.status = "ordered"
    item.status_label = get_status_label(item.status, lang)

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


def _recompute_summary(result: PlanResult, dataset: Dataset, *, lang: str = "ru") -> PlanSummary:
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
    all_warnings.extend(collect_dataset_demand_warnings(dataset, params, lang=lang))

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
        w_params = (
            ("overrun", budget_overrun_amount),
            ("planned_cost", total_planned_cost),
            ("budget", params.budget),
        )
        all_warnings.append(
            WarningMessage(
                code="budget_exceeded",
                level="budget",
                message=t(
                    "warn.budget_exceeded",
                    lang,
                    overrun=format_money_space(budget_overrun_amount),
                    planned_cost=format_money_space(total_planned_cost),
                    budget=format_money_space(params.budget),
                ),
                msg_key="warn.budget_exceeded",
                params=w_params,
            )
        )

    if dataset.has_baseline_prices and baseline_matched_skus > 0:
        baseline_basket_cost: float | None = baseline_basket_cost_acc
        matched_planned_cost: float | None = matched_planned_cost_acc
        basket_diff: float | None = baseline_basket_cost_acc - matched_planned_cost_acc
        if baseline_matched_skus < baseline_total_ordered_skus:
            w_params = (("matched", baseline_matched_skus), ("total", baseline_total_ordered_skus))
            all_warnings.append(
                WarningMessage(
                    code="partial_baseline_coverage",
                    level="dataset",
                    message=t("warn.partial_baseline_coverage", lang, **dict(w_params)),
                    msg_key="warn.partial_baseline_coverage",
                    params=w_params,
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
        assumptions=get_assumptions(lang),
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
    *,
    lang: str = "ru",
) -> PlanResult:
    """Выполняет полный расчёт плана закупок и распределение бюджета по приоритетам."""
    price_index = build_price_index(dataset, params.calc_date)
    items: list[PlanItem] = []
    items_by_sku: dict[str, PlanItem] = {}

    for sku_code in sorted(dataset.products):
        product = dataset.products[sku_code]
        demand = compute_sku_demand(product, dataset, params)
        selection = select_supplier_for_sku(product, demand, dataset, params, price_index, lang=lang)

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
            reason_code=selection.reason_code,
            reason_params=selection.reason_params,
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
        _refresh_item_status_and_formula(item, params, lang=lang)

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
                        message=t("warn.manual_edit_dropped_inactive", lang, sku_code=sku_code),
                        msg_key="warn.manual_edit_dropped_inactive",
                        params=(("sku_code", sku_code),),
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
                    lang=lang,
                )
            except ValueError as exc:
                reason_key = getattr(exc, "msg_key", None)
                reason_params_dict = getattr(exc, "msg_params", {})
                w_params: tuple[tuple[str, Any], ...] = (
                    ("sku_code", sku_code),
                    ("reason", str(exc)),
                    ("reason_key", reason_key),
                    ("reason_params", tuple(reason_params_dict.items())),
                )
                dropped_warnings.append(
                    WarningMessage(
                        code="manual_edit_dropped",
                        level="manual",
                        sku_code=sku_code,
                        message=t("warn.manual_edit_dropped_recalc", lang, sku_code=sku_code, reason=exc),
                        msg_key="warn.manual_edit_dropped_recalc",
                        params=w_params,
                    )
                )

    result.summary = _recompute_summary(result, dataset, lang=lang)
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
    lang: str = "ru",
) -> tuple[PlanItem, PlanSummary]:
    """Применяет локальную ручную правку поставщика и/или количества без изменения других строк."""
    item = result.items_by_sku.get(sku_code)
    if item is None:
        raise LocalizedValueError("manual.sku_not_found", lang=lang, sku_code=sku_code)
    if not item.is_active:
        raise LocalizedValueError("manual.sku_inactive", lang=lang, sku_code=sku_code)
    if supplier_code is None and planned_qty is None:
        raise LocalizedValueError("manual.missing_fields", lang=lang)

    if planned_qty is not None:
        if isinstance(planned_qty, bool) or not isinstance(planned_qty, int) or planned_qty < 0:
            raise LocalizedValueError("manual.invalid_qty", lang=lang)

    target_eval: EvaluatedOffer | None = None
    if supplier_code is not None:
        for candidate in item.active_offers:
            if candidate.offer.supplier_code == supplier_code:
                target_eval = candidate
                break
        if target_eval is None:
            raise LocalizedValueError(
                "manual.supplier_no_offer",
                lang=lang,
                supplier_code=supplier_code,
                sku_code=sku_code,
                calc_date=result.params.calc_date.isoformat(),
            )

    # Проверяем допустимость количества перед мутацией состояния строки
    effective_pack = target_eval.offer.pack_multiple if target_eval is not None else item.pack_multiple
    if planned_qty is not None:
        if effective_pack is None or (item.supplier_code is None and target_eval is None):
            raise LocalizedValueError("manual.no_selected_supplier", lang=lang, sku_code=sku_code)
        if planned_qty % effective_pack != 0:
            raise LocalizedValueError(
                "manual.not_multiple",
                lang=lang,
                planned_qty=planned_qty,
                pack_multiple=effective_pack,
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
            w_params = (
                ("name", item.name),
                ("sku_code", item.sku_code),
                ("supplier_name", target_eval.supplier_name),
                ("lead_time_days", target_eval.lead_time_days),
                ("coverage_days", f"{(item.coverage_days or 0.0):.2f}"),
                ("deficit_days", f"{target_eval.deficit_days:.2f}"),
                ("lost_sales_qty", f"{target_eval.lost_sales_qty:.2f}"),
                ("unit", item.unit),
            )
            item.warnings.append(
                WarningMessage(
                    code="inevitable_deficit",
                    level="sku",
                    sku_code=item.sku_code,
                    message=t("warn.inevitable_deficit_manual", lang, **dict(w_params)),
                    msg_key="warn.inevitable_deficit_manual",
                    params=w_params,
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
    r_params = {
        "supplier_name": item.supplier_name or "",
        "supplier_code": item.supplier_code or "",
        "planned_qty": item.planned_qty,
        "unit": item.unit,
        "planned_cost": f"{item.planned_cost:.2f}",
    }
    item.reason_code = "reason.manual"
    item.reason_params = r_params
    item.recommendation_reason = t("reason.manual", lang, **r_params)

    _refresh_item_status_and_formula(item, result.params, lang=lang)
    result.manual_overrides[sku_code] = ManualOverride(
        sku_code=sku_code,
        supplier_code=item.supplier_code,
        planned_qty=item.planned_qty,
    )
    result.summary = _recompute_summary(result, dataset, lang=lang)
    return item, result.summary
