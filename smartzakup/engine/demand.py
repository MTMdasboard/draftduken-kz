"""Расчёт среднедневных продаж, покрытия запасом и потребности по предложениям."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import timedelta

from ..i18n import t
from ..models import (
    EPSILON,
    Dataset,
    PlanParams,
    Product,
    Supplier,
    SupplierOffer,
    WarningMessage,
)


@dataclass(slots=True)
class DemandMetrics:
    """Метрики спроса и обеспеченности текущим запасом по одному SKU."""

    sku_code: str
    available_qty: float
    sales_in_window: float
    availability_days: int
    avg_daily_sales: float
    coverage_days: float | None
    stock_status: str  # "normal", "overstock", "no_sales", "no_sales_overstock", "inactive"
    is_overstock: bool
    warnings: list[WarningMessage] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class OfferNeedMetrics:
    """Расчёт потребности под конкретное предложение поставщика."""

    projected_stock: float
    raw_need: float
    lost_sales_qty: float
    deficit_days: float
    is_timely: bool
    order_qty: int
    order_cost: float
    rounding_overage: float


def collect_dataset_demand_warnings(
    dataset: Dataset,
    params: PlanParams,
    *,
    lang: str = "ru",
) -> list[WarningMessage]:
    """Формирует предупреждения уровня набора данных по окну истории продаж."""
    warnings: list[WarningMessage] = []
    window_start = params.calc_date - timedelta(days=params.history_days)
    window_end = params.calc_date - timedelta(days=1)

    if dataset.sales_max_date is not None and dataset.sales_max_date >= params.calc_date:
        w_params = (
            ("calc_date", params.calc_date.isoformat()),
            ("window_start", window_start.isoformat()),
            ("window_end", window_end.isoformat()),
        )
        warnings.append(
            WarningMessage(
                code="sales_after_calc_date",
                level="dataset",
                message=t("warn.sales_after_calc_date", lang, **dict(w_params)),
                msg_key="warn.sales_after_calc_date",
                params=w_params,
            )
        )

    if dataset.sales_min_date is None or dataset.sales_min_date > window_start:
        min_dt_str = dataset.sales_min_date.isoformat() if dataset.sales_min_date else ""
        w_params = (
            ("history_days", params.history_days),
            ("window_start", window_start.isoformat()),
            ("min_date", min_dt_str),
        )
        warnings.append(
            WarningMessage(
                code="incomplete_history",
                level="dataset",
                message=t(
                    "warn.incomplete_history",
                    lang,
                    history_days=params.history_days,
                    window_start=window_start.isoformat(),
                    min_date=min_dt_str or t("warn.no_data", lang),
                ),
                msg_key="warn.incomplete_history",
                params=w_params,
            )
        )

    return warnings


def compute_sku_demand(product: Product, dataset: Dataset, params: PlanParams) -> DemandMetrics:
    """Рассчитывает среднедневные продажи и покрытие запасом для одного SKU."""
    stock_rec = dataset.stocks.get(product.sku_code)
    available_qty = stock_rec.available_qty if stock_rec is not None else 0.0

    if not product.is_active:
        return DemandMetrics(
            sku_code=product.sku_code,
            available_qty=available_qty,
            sales_in_window=0.0,
            availability_days=0,
            avg_daily_sales=0.0,
            coverage_days=None,
            stock_status="inactive",
            is_overstock=False,
        )

    window_start = params.calc_date - timedelta(days=params.history_days)
    window_end = params.calc_date - timedelta(days=1)

    sku_sales = dataset.sales_by_sku.get(product.sku_code)
    sales_in_window = 0.0
    sales_avail_dates = set()
    if sku_sales:
        for dt, qty in sku_sales.items():
            if window_start <= dt <= window_end:
                sales_in_window += qty
                if qty > 0.0:
                    sales_avail_dates.add(dt)

    warnings: list[WarningMessage] = []
    if dataset.has_daily_stocks:
        avail_dates = set(sales_avail_dates)
        sku_daily = dataset.daily_stocks_by_sku.get(product.sku_code)
        if sku_daily:
            for dt, qty in sku_daily.items():
                if window_start <= dt <= window_end and qty > 0.0:
                    avail_dates.add(dt)
        availability_days = len(avail_dates)
        if availability_days > 0:
            avg_daily_sales = sales_in_window / availability_days
        else:
            avg_daily_sales = 0.0
            warnings.append(
                WarningMessage(
                    code="no_availability_in_window",
                    level="sku",
                    sku_code=product.sku_code,
                    message=t("warn.no_availability_in_window", "ru"),
                    msg_key="warn.no_availability_in_window",
                )
            )
    else:
        availability_days = params.history_days
        avg_daily_sales = sales_in_window / params.history_days

    if avg_daily_sales > 0.0:
        coverage_days: float | None = available_qty / avg_daily_sales
        is_overstock = coverage_days > (params.overstock_days_threshold + EPSILON)
        stock_status = "overstock" if is_overstock else "normal"
    else:
        coverage_days = None
        if available_qty > 0.0:
            stock_status = "no_sales_overstock"
            is_overstock = True
        else:
            stock_status = "no_sales"
            is_overstock = False

    return DemandMetrics(
        sku_code=product.sku_code,
        available_qty=available_qty,
        sales_in_window=sales_in_window,
        availability_days=availability_days,
        avg_daily_sales=avg_daily_sales,
        coverage_days=coverage_days,
        stock_status=stock_status,
        is_overstock=is_overstock,
        warnings=warnings,
    )


def evaluate_offer_need(
    offer: SupplierOffer,
    supplier: Supplier,
    available_qty: float,
    avg_daily_sales: float,
    coverage_days: float | None,
    coverage_period: int,
) -> OfferNeedMetrics:
    """Рассчитывает потребность, дефицит и округление до кратности упаковки по п. 5.4 ТЗ."""
    if avg_daily_sales <= 0.0 or coverage_days is None:
        return OfferNeedMetrics(
            projected_stock=available_qty,
            raw_need=0.0,
            lost_sales_qty=0.0,
            deficit_days=0.0,
            is_timely=True,
            order_qty=0,
            order_cost=0.0,
            rounding_overage=0.0,
        )

    lead = supplier.lead_time_days
    pack = offer.pack_multiple
    price = offer.unit_price

    projected_stock = max(0.0, available_qty - avg_daily_sales * lead)
    raw_need = max(0.0, avg_daily_sales * coverage_period - projected_stock)
    if raw_need <= EPSILON:
        raw_need = 0.0

    lost_sales_qty = max(0.0, avg_daily_sales * lead - available_qty)
    if lost_sales_qty <= EPSILON:
        lost_sales_qty = 0.0

    deficit_days = max(0.0, lead - coverage_days)
    if deficit_days <= EPSILON:
        deficit_days = 0.0

    is_timely = lead <= (coverage_days + EPSILON)

    if raw_need > 0.0:
        packs = int(math.ceil((raw_need / pack) - EPSILON))
        if packs < 1:
            packs = 1
        order_qty = packs * pack
    else:
        order_qty = 0

    order_cost = order_qty * price
    rounding_overage = max(0.0, order_qty - raw_need)

    return OfferNeedMetrics(
        projected_stock=projected_stock,
        raw_need=raw_need,
        lost_sales_qty=lost_sales_qty,
        deficit_days=deficit_days,
        is_timely=is_timely,
        order_qty=order_qty,
        order_cost=order_cost,
        rounding_overage=rounding_overage,
    )
