"""Модели данных, параметры расчёта и структуры результатов DraftDuken KZ."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .i18n import MVP_ASSUMPTIONS_BY_LANG, format_warning, t

# Допуск для защиты от ошибок двоичной арифметики при округлении ceil/floor
EPSILON: float = 1e-9

# Явные допущения первой версии (раздел 3 ТЗ v0.2)
MVP_ASSUMPTIONS: tuple[str, ...] = MVP_ASSUMPTIONS_BY_LANG["ru"]


class LocalizedValueError(ValueError):
    """Исключение ValueError с ключом локализации и параметрами шаблона."""

    def __init__(self, msg_key: str, *, lang: str = "ru", **params: Any) -> None:
        self.msg_key = msg_key
        self.msg_params = params
        super().__init__(t(msg_key, lang, **params))


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """Единичная ошибка валидации входных таблиц с точным указанием места."""

    file: str
    row: int | None
    column: str | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        """Преобразование ошибки в словарь для сериализации в JSON/API."""
        return {
            "file": self.file,
            "row": self.row,
            "column": self.column,
            "message": self.message,
        }


class ValidationError(ValueError):
    """Блокирующая ошибка загрузки и проверки входных CSV-таблиц."""

    def __init__(self, issues: list[ValidationIssue], *, lang: str = "ru") -> None:
        self.issues: list[ValidationIssue] = list(issues)
        summary_lines = []
        for issue in self.issues[:10]:
            parts = [issue.file]
            if issue.row is not None:
                parts.append(t("err.row_label", lang, row=issue.row))
            if issue.column:
                parts.append(t("err.col_label", lang, column=issue.column))
            summary_lines.append(f"[{', '.join(parts)}] {issue.message}")
        if len(self.issues) > 10:
            summary_lines.append(t("err.more_errors", lang, count=len(self.issues) - 10))
        super().__init__(t("err.validation_header", lang) + "\n".join(summary_lines))


@dataclass(frozen=True, slots=True)
class WarningMessage:
    """Неблокирующее предупреждение уровня набора данных, расчёта или SKU."""

    code: str
    level: str  # "dataset", "sku", "budget", "manual"
    message: str
    sku_code: str | None = None
    msg_key: str | None = None
    params: tuple[tuple[str, Any], ...] = ()

    def to_dict(self, *, lang: str = "ru") -> dict[str, Any]:
        """Преобразование предупреждения в словарь."""
        return {
            "code": self.code,
            "level": self.level,
            "message": format_warning(self.code, self.msg_key, self.params, self.message, lang=lang),
            "sku_code": self.sku_code,
        }


# ---------------------------------------------------------------------------
# Входные сущности (строго по docs/data_format.md)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Product:
    """Товар из справочника products.csv."""

    sku_code: str
    name: str
    category: str
    unit: str
    retail_price: float
    is_active: bool = True
    safety_stock_days: float = 0.0


@dataclass(frozen=True, slots=True)
class SaleRecord:
    """Запись о продажах за дату из sales.csv."""

    date: date
    sku_code: str
    qty_sold: float


@dataclass(frozen=True, slots=True)
class StockRecord:
    """Текущий остаток товара на дату снимка из stocks.csv."""

    snapshot_date: date
    sku_code: str
    available_qty: float
    in_transit_qty: float = 0.0
    expected_delivery_date: date | None = None


@dataclass(frozen=True, slots=True)
class Supplier:
    """Поставщик из справочника suppliers.csv."""

    supplier_code: str
    name: str
    lead_time_days: int
    min_order_amount: float = 0.0
    delivery_cost: float = 0.0


@dataclass(frozen=True, slots=True)
class SupplierOffer:
    """Строка прайс-листа поставщика из supplier_offers.csv."""

    supplier_code: str
    sku_code: str
    unit_price: float
    pack_multiple: int
    price_date: date
    valid_from: date
    valid_to: date
    in_stock: bool = True
    source: str = "прайс"


@dataclass(frozen=True, slots=True)
class DailyStockRecord:
    """Запись ежедневного остатка из daily_stocks.csv."""

    date: date
    sku_code: str
    available_qty: float


@dataclass(frozen=True, slots=True)
class BaselinePrice:
    """Базовая цена товара из baseline_prices.csv."""

    sku_code: str
    baseline_price: float
    price_date: date
    source: str


@dataclass(frozen=True, slots=True)
class PurchaseInvoice:
    """Фактическая закупка по накладной из purchase_invoices.csv."""

    invoice_date: date
    supplier_code: str
    sku_code: str
    unit_price: float
    qty: float | None = None
    invoice_no: str = ""


@dataclass(slots=True)
class Dataset:
    """Проверенный и проиндексированный набор входных таблиц."""

    products: dict[str, Product]
    sales: list[SaleRecord]
    sales_by_sku: dict[str, dict[date, float]]
    stocks: dict[str, StockRecord]
    snapshot_date: date
    suppliers: dict[str, Supplier]
    offers: list[SupplierOffer]
    offers_by_sku: dict[str, list[SupplierOffer]]
    daily_stocks: list[DailyStockRecord]
    daily_stocks_by_sku: dict[str, dict[date, float]]
    has_daily_stocks: bool
    baseline_prices: dict[str, BaselinePrice]
    has_baseline_prices: bool
    purchase_invoices: list[PurchaseInvoice]
    invoices_by_pair: dict[tuple[str, str], list[PurchaseInvoice]]
    has_purchase_invoices: bool
    sales_min_date: date | None
    sales_max_date: date | None
    load_warnings: list[WarningMessage] = field(default_factory=list)
    dataset_name: str = "uploaded"


# ---------------------------------------------------------------------------
# Параметры и модели расчёта плана закупок
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PlanParams:
    """Параметры расчёта плана закупок."""

    calc_date: date
    history_days: int = 30
    coverage_period: int = 4
    budget: float = 0.0
    overstock_days_threshold: float = 30.0
    preserve_manual_edits: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.calc_date, date):
            raise LocalizedValueError("param.calc_date_type")
        if isinstance(self.history_days, bool) or not isinstance(self.history_days, int) or self.history_days < 1:
            raise LocalizedValueError("param.history_days_min")
        if isinstance(self.coverage_period, bool) or not isinstance(self.coverage_period, int) or self.coverage_period < 1:
            raise LocalizedValueError("param.coverage_period_min")
        if self.budget < 0:
            raise LocalizedValueError("param.budget_negative")
        if self.overstock_days_threshold < 0:
            raise LocalizedValueError("param.overstock_negative")


def build_plan_params(
    *,
    calc_date: date,
    history_days: int = 30,
    coverage_period: int = 4,
    budget: float = 0.0,
    overstock_days_threshold: float = 30.0,
    preserve_manual_edits: bool = False,
    lang: str = "ru",
) -> PlanParams:
    """Создаёт PlanParams с локализованной проверкой значений."""
    if not isinstance(calc_date, date):
        raise LocalizedValueError("param.calc_date_type", lang=lang)
    if isinstance(history_days, bool) or not isinstance(history_days, int) or history_days < 1:
        raise LocalizedValueError("param.history_days_min", lang=lang)
    if isinstance(coverage_period, bool) or not isinstance(coverage_period, int) or coverage_period < 1:
        raise LocalizedValueError("param.coverage_period_min", lang=lang)
    if budget < 0:
        raise LocalizedValueError("param.budget_negative", lang=lang)
    if overstock_days_threshold < 0:
        raise LocalizedValueError("param.overstock_negative", lang=lang)
    return PlanParams(
        calc_date=calc_date,
        history_days=history_days,
        coverage_period=coverage_period,
        budget=budget,
        overstock_days_threshold=overstock_days_threshold,
        preserve_manual_edits=preserve_manual_edits,
    )


@dataclass(frozen=True, slots=True)
class PriceDelta:
    """Отклонение текущей цены от базовой (в тенге и процентах)."""

    base_price: float
    delta_amount: float
    delta_pct: float
    base_date: date | None = None
    reference: str = ""


@dataclass(frozen=True, slots=True)
class OfferPriceAnalysis:
    """Сравнения актуального предложения по истории цен и рынку."""

    vs_prev_offer: PriceDelta | None = None
    vs_last_invoice: PriceDelta | None = None
    vs_best_other_supplier: PriceDelta | None = None


@dataclass(slots=True)
class EvaluatedOffer:
    """Оценка конкретного предложения поставщика для SKU на дату расчёта."""

    offer: SupplierOffer
    supplier_name: str
    lead_time_days: int
    is_active: bool
    exclusion_reason: str | None = None
    exclusion_code: str | None = None
    exclusion_params: dict[str, Any] = field(default_factory=dict)
    projected_stock: float = 0.0
    raw_need: float = 0.0
    lost_sales_qty: float = 0.0
    deficit_days: float = 0.0
    order_qty: int = 0
    order_cost: float = 0.0
    rounding_overage: float = 0.0
    is_timely: bool = True
    price_analysis: OfferPriceAnalysis | None = None


@dataclass(frozen=True, slots=True)
class ManualOverride:
    """Сохранённая ручная корректировка пользователя по SKU."""

    sku_code: str
    supplier_code: str | None = None
    planned_qty: int | None = None


@dataclass(slots=True)
class PlanItem:
    """Итоговая строка плана закупок по одному SKU."""

    sku_code: str
    name: str
    category: str
    unit: str
    retail_price: float
    is_active: bool
    available_qty: float
    avg_daily_sales: float
    availability_days: int
    sales_in_window: float
    coverage_days: float | None
    stock_status: str  # "normal", "deficit_risk", "overstock", "no_sales", "no_sales_overstock", "inactive"

    # Поля выбранного предложения (или None, если предложений нет / товар неактивен)
    supplier_code: str | None = None
    supplier_name: str | None = None
    lead_time_days: int | None = None
    unit_price: float | None = None
    pack_multiple: int | None = None
    price_date: date | None = None
    projected_stock: float = 0.0
    raw_need: float = 0.0
    lost_sales_qty: float = 0.0
    deficit_days: float = 0.0
    is_timely: bool = True
    order_qty: int = 0
    order_cost: float = 0.0
    rounding_overage: float = 0.0

    # Бюджет, маржа и ручные правки
    priority_rank: int | None = None
    daily_gross_profit: float = 0.0
    gross_margin_pct: float | None = None
    planned_qty: int = 0
    planned_cost: float = 0.0
    unmet_qty: int = 0
    unmet_cost: float = 0.0
    post_delivery_coverage: float | None = None

    # Статусы и флаги для UI и фильтрации
    status: str = "no_order_needed"
    status_label: str = "Заказ не требуется"
    has_deficit_risk: bool = False
    is_overstock: bool = False
    is_unmet_budget: bool = False
    is_no_supplier: bool = False
    is_manual: bool = False

    # Справочные цены и расшифровка
    baseline_price: float | None = None
    recommendation_reason: str = ""
    reason_code: str = ""
    reason_params: dict[str, Any] = field(default_factory=dict)
    formula_breakdown: dict[str, Any] = field(default_factory=dict)
    warnings: list[WarningMessage] = field(default_factory=list)
    price_analysis: OfferPriceAnalysis | None = None
    active_offers: list[EvaluatedOffer] = field(default_factory=list)
    excluded_offers: list[EvaluatedOffer] = field(default_factory=list)


@dataclass(slots=True)
class PlanSummary:
    """Сводные показатели и предупреждения по всему плану закупок."""

    calc_date: date
    total_skus: int
    active_skus: int
    inactive_skus: int
    deficit_risk_skus: int
    overstock_skus: int
    no_sales_skus: int
    no_supplier_skus: int
    ordered_skus: int
    unmet_budget_skus: int
    manual_edited_skus: int
    budget: float
    total_need_cost: float
    total_planned_cost: float
    remaining_budget: float
    budget_exceeded: bool
    budget_overrun_amount: float
    total_unmet_qty: int
    total_unmet_cost: float
    baseline_matched_skus: int
    baseline_total_ordered_skus: int
    baseline_basket_cost: float | None
    matched_planned_cost: float | None
    basket_diff: float | None
    warnings: list[WarningMessage] = field(default_factory=list)
    assumptions: tuple[str, ...] = MVP_ASSUMPTIONS


@dataclass(slots=True)
class PlanTimings:
    """Замеры длительности ключевых операций (в миллисекундах)."""

    load_ms: float = 0.0
    calc_ms: float = 0.0
    recalc_ms: float = 0.0
    export_ms: float = 0.0


@dataclass(slots=True)
class PlanResult:
    """Полный результат расчёта плана закупок в рамках сессии."""

    params: PlanParams
    items: list[PlanItem]
    items_by_sku: dict[str, PlanItem]
    summary: PlanSummary
    manual_overrides: dict[str, ManualOverride] = field(default_factory=dict)
    timings: PlanTimings = field(default_factory=PlanTimings)
