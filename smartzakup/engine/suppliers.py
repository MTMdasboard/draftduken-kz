"""Фильтрация актуальных предложений и выбор лучшего поставщика по п. 5.5 ТЗ."""

from __future__ import annotations

from dataclasses import dataclass, field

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
    warnings: list[WarningMessage] = field(default_factory=list)


def select_supplier_for_sku(
    product: Product,
    demand: DemandMetrics,
    dataset: Dataset,
    params: PlanParams,
    price_index: PriceIndex,
) -> SupplierSelectionResult:
    """Отбирает актуальные предложения на calc_date и выбирает поставщика по п. 5.5 ТЗ."""
    if not product.is_active:
        return SupplierSelectionResult(
            selected_offer=None,
            recommendation_reason="Товар помечен как неактивный и исключён из расчёта заказа.",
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
                excluded_offers.append(
                    EvaluatedOffer(
                        offer=offer,
                        supplier_name=supplier.name,
                        lead_time_days=supplier.lead_time_days,
                        is_active=False,
                        exclusion_reason=f"Дата прайса ({offer.price_date}) позже даты расчёта ({calc_date}).",
                    )
                )
            elif offer.valid_to < calc_date:
                excluded_offers.append(
                    EvaluatedOffer(
                        offer=offer,
                        supplier_name=supplier.name,
                        lead_time_days=supplier.lead_time_days,
                        is_active=False,
                        exclusion_reason=f"Предложение просрочено (действовало до {offer.valid_to}).",
                    )
                )
            elif offer.valid_from > calc_date:
                excluded_offers.append(
                    EvaluatedOffer(
                        offer=offer,
                        supplier_name=supplier.name,
                        lead_time_days=supplier.lead_time_days,
                        is_active=False,
                        exclusion_reason=f"Предложение ещё не действует (начало {offer.valid_from}).",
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
            excluded_offers.append(
                EvaluatedOffer(
                    offer=older_offer,
                    supplier_name=supplier.name,
                    lead_time_days=supplier.lead_time_days,
                    is_active=False,
                    exclusion_reason=f"Заменено более свежим прайсом от {latest_offer.price_date}.",
                )
            )

        if not latest_offer.in_stock:
            excluded_offers.append(
                EvaluatedOffer(
                    offer=latest_offer,
                    supplier_name=supplier.name,
                    lead_time_days=supplier.lead_time_days,
                    is_active=False,
                    exclusion_reason="Товар отсутствует в наличии у поставщика (in_stock = 0).",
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
            warnings.append(
                WarningMessage(
                    code="no_supplier",
                    level="sku",
                    sku_code=product.sku_code,
                    message=(
                        f"Для товара '{product.name}' ({product.sku_code}) со спросом "
                        f"{demand.avg_daily_sales:.2f} {product.unit}/дн. нет актуальных предложений поставщиков."
                    ),
                )
            )
            return SupplierSelectionResult(
                selected_offer=None,
                active_offers=active_offers,
                excluded_offers=excluded_offers,
                is_no_supplier=True,
                recommendation_reason="Потребность не обеспечена поставщиком (нет актуальных предложений).",
                warnings=warnings,
            )
        return SupplierSelectionResult(
            selected_offer=None,
            active_offers=active_offers,
            excluded_offers=excluded_offers,
            recommendation_reason="Продаж в окне истории нет; актуальных предложений также нет.",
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
            recommendation_reason="Продаж в окне истории нет — заказ не требуется (поставщик показан справочно).",
        )

    # Сценарий 2: среди своевременных предложений есть хотя бы одно с raw_need == 0
    zero_need_timely = [e for e in active_offers if e.is_timely and e.raw_need <= EPSILON]
    if zero_need_timely:
        selected = min(
            zero_need_timely,
            key=lambda e: (e.offer.unit_price, e.lead_time_days, e.offer.supplier_code),
        )
        return SupplierSelectionResult(
            selected_offer=selected,
            active_offers=active_offers,
            excluded_offers=excluded_offers,
            recommendation_reason=(
                f"Текущего запаса ({demand.coverage_days:.2f} дн.) достаточно на срок поставки и период покрытия "
                f"— заказ не требуется."
            ),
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
        reason = (
            f"Своевременная поставка (L={selected.lead_time_days} дн. ≤ покрытия {demand.coverage_days:.2f} дн.); "
            f"минимальная итоговая стоимость заказа {selected.order_cost:.2f} ₸ "
            f"(кратность {selected.offer.pack_multiple})."
        )
        return SupplierSelectionResult(
            selected_offer=selected,
            active_offers=active_offers,
            excluded_offers=excluded_offers,
            has_deficit_risk=False,
            recommendation_reason=reason,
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
    warnings.append(
        WarningMessage(
            code="inevitable_deficit",
            level="sku",
            sku_code=product.sku_code,
            message=(
                f"Неизбежный дефицит по '{product.name}' ({product.sku_code}): "
                f"поставщик {selected.supplier_name} доставит за {selected.lead_time_days} дн. "
                f"при покрытии {demand.coverage_days:.2f} дн. "
                f"(дефицит {selected.deficit_days:.2f} дн., возможные потерянные продажи {selected.lost_sales_qty:.2f} {product.unit})."
            ),
        )
    )
    reason = (
        f"Неизбежный дефицит до поставки ({selected.deficit_days:.2f} дн.): выбран поставщик с минимальным "
        f"сроком доставки L={selected.lead_time_days} дн. (потенциально потерянные продажи {selected.lost_sales_qty:.2f} {product.unit})."
    )
    return SupplierSelectionResult(
        selected_offer=selected,
        active_offers=active_offers,
        excluded_offers=excluded_offers,
        has_deficit_risk=True,
        recommendation_reason=reason,
        warnings=warnings,
    )
