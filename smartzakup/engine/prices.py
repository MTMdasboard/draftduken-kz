"""Индексация истории закупочных цен, накладных и расчёт ценовых отклонений."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from ..models import (
    Dataset,
    OfferPriceAnalysis,
    PriceDelta,
    PurchaseInvoice,
    SupplierOffer,
)

if TYPE_CHECKING:
    from ..models import EvaluatedOffer, PlanResult


@dataclass(slots=True)
class PriceIndex:
    """Предварительно проиндексированные прайсы и последние накладные по (supplier, sku)."""

    offers_by_pair: dict[tuple[str, str], list[SupplierOffer]]
    last_invoice_by_pair: dict[tuple[str, str], PurchaseInvoice]


def build_price_index(dataset: Dataset, calc_date: date) -> PriceIndex:
    """Строит индекс прайс-листов и последних накладных на дату расчёта."""
    offers_by_pair: dict[tuple[str, str], list[SupplierOffer]] = {}
    for offer in dataset.offers:
        offers_by_pair.setdefault((offer.supplier_code, offer.sku_code), []).append(offer)
    for pair_offers in offers_by_pair.values():
        pair_offers.sort(key=lambda o: o.price_date)

    last_invoice_by_pair: dict[tuple[str, str], PurchaseInvoice] = {}
    for pair, inv_list in dataset.invoices_by_pair.items():
        latest: PurchaseInvoice | None = None
        for inv in inv_list:
            if inv.invoice_date <= calc_date:
                if latest is None or inv.invoice_date >= latest.invoice_date:
                    latest = inv
        if latest is not None:
            last_invoice_by_pair[pair] = latest

    return PriceIndex(
        offers_by_pair=offers_by_pair,
        last_invoice_by_pair=last_invoice_by_pair,
    )


def _make_delta(
    current_price: float,
    base_price: float,
    *,
    base_date: date | None = None,
    reference: str = "",
) -> PriceDelta:
    """Вычисляет абсолютное (₸) и процентное (%) отклонение цены."""
    diff = current_price - base_price
    pct = (diff / base_price) * 100.0 if base_price > 0.0 else 0.0
    return PriceDelta(
        base_price=base_price,
        delta_amount=diff,
        delta_pct=pct,
        base_date=base_date,
        reference=reference,
    )


def analyze_offer_prices(
    offer: SupplierOffer,
    active_offers_for_sku: list[EvaluatedOffer],
    price_index: PriceIndex,
) -> OfferPriceAnalysis:
    """Выполняет 3 сравнения закупочной цены для актуального предложения (п. 5.6 ТЗ)."""
    pair = (offer.supplier_code, offer.sku_code)

    # 1. К предыдущему прайсу этого же поставщика (ближайшая запись с price_date < current)
    vs_prev: PriceDelta | None = None
    pair_offers = price_index.offers_by_pair.get(pair)
    if pair_offers:
        prev_offer: SupplierOffer | None = None
        for candidate in pair_offers:
            if candidate.price_date < offer.price_date:
                prev_offer = candidate
            else:
                break
        if prev_offer is not None:
            vs_prev = _make_delta(
                offer.unit_price,
                prev_offer.unit_price,
                base_date=prev_offer.price_date,
                reference=prev_offer.source,
            )

    # 2. К фактической цене последней накладной этого поставщика (invoice_date <= calc_date)
    vs_invoice: PriceDelta | None = None
    last_inv = price_index.last_invoice_by_pair.get(pair)
    if last_inv is not None:
        vs_invoice = _make_delta(
            offer.unit_price,
            last_inv.unit_price,
            base_date=last_inv.invoice_date,
            reference=last_inv.invoice_no or "накладная",
        )

    # 3. К лучшей актуальной цене среди других поставщиков по тому же SKU
    vs_best_other: PriceDelta | None = None
    best_other: EvaluatedOffer | None = None
    for other in active_offers_for_sku:
        if other.offer.supplier_code == offer.supplier_code:
            continue
        if best_other is None or other.offer.unit_price < best_other.offer.unit_price:
            best_other = other
    if best_other is not None:
        vs_best_other = _make_delta(
            offer.unit_price,
            best_other.offer.unit_price,
            base_date=best_other.offer.price_date,
            reference=best_other.supplier_name,
        )

    return OfferPriceAnalysis(
        vs_prev_offer=vs_prev,
        vs_last_invoice=vs_invoice,
        vs_best_other_supplier=vs_best_other,
    )


def build_price_analysis_rows(result: PlanResult) -> list[dict[str, Any]]:
    """Формирует плоский список записей для таблицы анализа закупочных цен."""
    rows: list[dict[str, Any]] = []
    for item in result.items:
        if not item.is_active:
            continue
        for eval_offer in item.active_offers:
            pa = eval_offer.price_analysis or OfferPriceAnalysis()
            rows.append(
                {
                    "sku_code": item.sku_code,
                    "sku_name": item.name,
                    "category": item.category,
                    "supplier_code": eval_offer.offer.supplier_code,
                    "supplier_name": eval_offer.supplier_name,
                    "is_selected": eval_offer.offer.supplier_code == item.supplier_code,
                    "unit_price": eval_offer.offer.unit_price,
                    "price_date": eval_offer.offer.price_date.isoformat(),
                    "prev_offer_price": pa.vs_prev_offer.base_price if pa.vs_prev_offer else None,
                    "prev_offer_delta": pa.vs_prev_offer.delta_amount if pa.vs_prev_offer else None,
                    "prev_offer_delta_pct": pa.vs_prev_offer.delta_pct if pa.vs_prev_offer else None,
                    "last_invoice_price": pa.vs_last_invoice.base_price if pa.vs_last_invoice else None,
                    "last_invoice_delta": pa.vs_last_invoice.delta_amount if pa.vs_last_invoice else None,
                    "last_invoice_delta_pct": pa.vs_last_invoice.delta_pct if pa.vs_last_invoice else None,
                    "best_other_price": (
                        pa.vs_best_other_supplier.base_price if pa.vs_best_other_supplier else None
                    ),
                    "best_other_delta": (
                        pa.vs_best_other_supplier.delta_amount if pa.vs_best_other_supplier else None
                    ),
                    "best_other_delta_pct": (
                        pa.vs_best_other_supplier.delta_pct if pa.vs_best_other_supplier else None
                    ),
                    "best_other_supplier": (
                        pa.vs_best_other_supplier.reference if pa.vs_best_other_supplier else None
                    ),
                }
            )
    return rows
