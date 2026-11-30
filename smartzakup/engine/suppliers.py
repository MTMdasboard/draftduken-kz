"""Фильтрация актуальных предложений и выбор лучшего поставщика по п. 5.5 ТЗ."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..i18n import t
from ..models import (
    EPSILON,
    Dataset,
    EvaluatedOffer,
    PlanParams,
    Product,
    SupplierOffer,
    WarningMessage,
)
from .demand import DemandMetrics, evaluate_offer_need
from .prices import PriceIndex, analyze_offer_prices


@dataclass(slots=True)
class SupplierSelectionResult:
    """Результат отбора и выбора поставщика для одного SKU."""

    selected_offer: EvaluatedOffer | None
    active_offers: list[EvaluatedOffer] = field(default_factory=list)
    excluded_offers: list[EvaluatedOffer] = field(default_factory=list)
    has_deficit_risk: bool = False
    is_no_supplier: bool = False
    recommendation_reason: str = ""
    reason_code: str = ""
    reason_params: dict[str, Any] = field(default_factory=dict)
    warnings: list[WarningMessage] = field(default_factory=list)


def select_supplier_for_sku(
    product: Product,
    demand: DemandMetrics,
    dataset: Dataset,
    params: PlanParams,
    price_index: PriceIndex,
    *,
    lang: str = "ru",
) -> SupplierSelectionResult:
    """Отбирает актуальные предложения на calc_date и выбирает поставщика по п. 5.5 ТЗ."""
    if not product.is_active:
        return SupplierSelectionResult(
            selected_offer=None,
            recommendation_reason=t("reason.inactive", lang),
            reason_code="reason.inactive",
        )

    calc_date = params.calc_date
    raw_offers = dataset.offers_by_sku.get(product.sku_code, [])

    by_supplier: dict[str, list[SupplierOffer]] = {}
    for offer in raw_offers:
        by_supplier.setdefault(offer.supplier_code, []).append(offer)

    active_offers: list[EvaluatedOffer] = []
    excluded_offers: list[EvaluatedOffer] = []

    for sup_code in sorted(by_supplier):
        supplier = dataset.suppliers[sup_code]
        sup_offers = by_supplier[sup_code]

        valid_for_date: list[SupplierOffer] = []
        for offer in sup_offers:
            if offer.price_date > calc_date:
                ex_params = {"price_date": offer.price_date.isoformat(), "calc_date": calc_date.isoformat()}
                excluded_offers.append(
                    EvaluatedOffer(
                        offer=offer,
                        supplier_name=supplier.name,
                        lead_time_days=supplier.lead_time_days,
                        is_active=False,
                        exclusion_reason=t("excl.price_after_calc", lang, **ex_params),
                        exclusion_code="excl.price_after_calc",
                        exclusion_params=ex_params,
                    )
                )
            elif offer.valid_to < calc_date:
                ex_params = {"valid_to": offer.valid_to.isoformat()}
                excluded_offers.append(
                    EvaluatedOffer(
                        offer=offer,
                        supplier_name=supplier.name,
                        lead_time_days=supplier.lead_time_days,
                        is_active=False,
                        exclusion_reason=t("excl.expired", lang, **ex_params),
                        exclusion_code="excl.expired",
                        exclusion_params=ex_params,
                    )
                )
            elif offer.valid_from > calc_date:
                ex_params = {"valid_from": offer.valid_from.isoformat()}
                excluded_offers.append(
                    EvaluatedOffer(
                        offer=offer,
                        supplier_name=supplier.name,
                        lead_time_days=supplier.lead_time_days,
                        is_active=False,
                        exclusion_reason=t("excl.not_started", lang, **ex_params),
                        exclusion_code="excl.not_started",
                        exclusion_params=ex_params,
                    )
                )
            else:
                valid_for_date.append(offer)

        if not valid_for_date:
            continue

        # Актуальной считается запись с максимальной price_date <= calc_date среди действующих
        valid_for_date.sort(key=lambda o: o.price_date)
        latest_offer = valid_for_date[-1]
        for older_offer in valid_for_date[:-1]:
            ex_params = {"latest_price_date": latest_offer.price_date.isoformat()}
            excluded_offers.append(
                EvaluatedOffer(
                    offer=older_offer,
                    supplier_name=supplier.name,
                    lead_time_days=supplier.lead_time_days,
                    is_active=False,
                    exclusion_reason=t("excl.superseded", lang, **ex_params),
                    exclusion_code="excl.superseded",
                    exclusion_params=ex_params,
                )
            )

        if not latest_offer.in_stock:
            excluded_offers.append(
                EvaluatedOffer(
                    offer=latest_offer,
                    supplier_name=supplier.name,
                    lead_time_days=supplier.lead_time_days,
                    is_active=False,
                    exclusion_reason=t("excl.out_of_stock", lang),
                    exclusion_code="excl.out_of_stock",
                )
            )
            continue

        need = evaluate_offer_need(
            latest_offer,
            supplier,
            demand.available_qty,
            demand.avg_daily_sales,
            demand.coverage_days,
            params.coverage_period,
        )
        active_offers.append(
            EvaluatedOffer(
                offer=latest_offer,
                supplier_name=supplier.name,
                lead_time_days=supplier.lead_time_days,
                is_active=True,
                projected_stock=need.projected_stock,
                raw_need=need.raw_need,
                lost_sales_qty=need.lost_sales_qty,
                deficit_days=need.deficit_days,
                order_qty=need.order_qty,
                order_cost=need.order_cost,
                rounding_overage=need.rounding_overage,
                is_timely=need.is_timely,
            )
        )

    # После сбора всех активных предложений рассчитываем сравнение цен (включая vs_best_other_supplier)
    for eval_offer in active_offers:
        eval_offer.price_analysis = analyze_offer_prices(eval_offer.offer, active_offers, price_index)

    warnings: list[WarningMessage] = []

    if not active_offers:
        if demand.avg_daily_sales > 0.0:
            w_params = (
                ("name", product.name),
                ("sku_code", product.sku_code),
                ("avg", f"{demand.avg_daily_sales:.2f}"),
                ("unit", product.unit),
            )
            warnings.append(
                WarningMessage(
                    code="no_supplier",
                    level="sku",
                    sku_code=product.sku_code,
                    message=t("warn.no_supplier", lang, **dict(w_params)),
                    msg_key="warn.no_supplier",
                    params=w_params,
                )
            )
            return SupplierSelectionResult(
                selected_offer=None,
                active_offers=active_offers,
                excluded_offers=excluded_offers,
                is_no_supplier=True,
                recommendation_reason=t("reason.no_supplier", lang),
                reason_code="reason.no_supplier",
                warnings=warnings,
            )
        return SupplierSelectionResult(
            selected_offer=None,
            active_offers=active_offers,
            excluded_offers=excluded_offers,
            recommendation_reason=t("reason.no_sales_no_offers", lang),
            reason_code="reason.no_sales_no_offers",
        )

    # Сценарий 1: нулевые продажи (справочно показываем минимальную цену)
    if demand.avg_daily_sales <= 0.0:
        selected = min(
            active_offers,
            key=lambda e: (e.offer.unit_price, e.lead_time_days, e.offer.supplier_code),
        )
        return SupplierSelectionResult(
            selected_offer=selected,
            active_offers=active_offers,
            excluded_offers=excluded_offers,
            recommendation_reason=t("reason.no_sales_with_offer", lang),
            reason_code="reason.no_sales_with_offer",
        )

    # Сценарий 2: среди своевременных предложений есть хотя бы одно с raw_need == 0
    zero_need_timely = [e for e in active_offers if e.is_timely and e.raw_need <= EPSILON]
    if zero_need_timely:
        selected = min(
            zero_need_timely,
            key=lambda e: (e.offer.unit_price, e.lead_time_days, e.offer.supplier_code),
        )
        r_params = {"coverage_days": f"{(demand.coverage_days or 0.0):.2f}"}
        return SupplierSelectionResult(
            selected_offer=selected,
            active_offers=active_offers,
            excluded_offers=excluded_offers,
            recommendation_reason=t("reason.sufficient_stock", lang, **r_params),
            reason_code="reason.sufficient_stock",
            reason_params=r_params,
        )

    # Сценарий 3: заказ требуется (avg_daily_sales > 0 и raw_need > 0 для всех предложений)
    timely_offers = [e for e in active_offers if e.is_timely]
    if timely_offers:
        selected = min(
            timely_offers,
            key=lambda e: (
                round(e.order_cost, 6),
                round(e.rounding_overage, 6),
                e.lead_time_days,
                e.offer.supplier_code,
            ),
        )
        r_params = {
            "lead_time_days": selected.lead_time_days,
            "coverage_days": f"{(demand.coverage_days or 0.0):.2f}",
            "order_cost": f"{selected.order_cost:.2f}",
            "pack_multiple": selected.offer.pack_multiple,
        }
        reason = t("reason.timely", lang, **r_params)
        return SupplierSelectionResult(
            selected_offer=selected,
            active_offers=active_offers,
            excluded_offers=excluded_offers,
            has_deficit_risk=False,
            recommendation_reason=reason,
            reason_code="reason.timely",
            reason_params=r_params,
        )

    # Сценарий 4 (Случай Б): неизбежный дефицит — ни один поставщик не успевает доставить вовремя
    selected = min(
        active_offers,
        key=lambda e: (
            e.lead_time_days,
            round(e.order_cost, 6),
            round(e.rounding_overage, 6),
            e.offer.supplier_code,
        ),
    )
    w_params = (
        ("name", product.name),
        ("sku_code", product.sku_code),
        ("supplier_name", selected.supplier_name),
        ("lead_time_days", selected.lead_time_days),
        ("coverage_days", f"{(demand.coverage_days or 0.0):.2f}"),
        ("deficit_days", f"{selected.deficit_days:.2f}"),
        ("lost_sales_qty", f"{selected.lost_sales_qty:.2f}"),
        ("unit", product.unit),
    )
    warnings.append(
        WarningMessage(
            code="inevitable_deficit",
            level="sku",
            sku_code=product.sku_code,
            message=t("warn.inevitable_deficit", lang, **dict(w_params)),
            msg_key="warn.inevitable_deficit",
            params=w_params,
        )
    )
    r_params = {
        "deficit_days": f"{selected.deficit_days:.2f}",
        "lead_time_days": selected.lead_time_days,
        "lost_sales_qty": f"{selected.lost_sales_qty:.2f}",
        "unit": product.unit,
    }
    reason = t("reason.inevitable_deficit", lang, **r_params)
    return SupplierSelectionResult(
        selected_offer=selected,
        active_offers=active_offers,
        excluded_offers=excluded_offers,
        has_deficit_risk=True,
        recommendation_reason=reason,
        reason_code="reason.inevitable_deficit",
        reason_params=r_params,
        warnings=warnings,
    )
