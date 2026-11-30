"""HTTP-сервер на стандартной библиотеке Python и обработчик API DraftDuken KZ."""

from __future__ import annotations

import email.parser
import email.policy
import json
import math
import time
import urllib.parse
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .demo_generator import generate_preset, get_preset_info, list_presets
from .engine.exporter import (
    build_supplier_orders,
    export_all_orders_zip,
    export_supplier_order_csv,
)
from .engine.prices import build_price_analysis_rows
from .i18n import (
    format_exclusion,
    format_money_space,
    format_price_reference,
    format_reason,
    get_assumptions,
    get_preset_texts,
    get_status_label,
    normalize_lang,
    t,
)
from .loaders import OPTIONAL_FILES, REQUIRED_FILES, load_dataset
from .models import (
    EPSILON,
    Dataset,
    EvaluatedOffer,
    OfferPriceAnalysis,
    PlanItem,
    PlanParams,
    PlanSummary,
    PriceDelta,
    ValidationError,
    build_plan_params,
)
from .storage import InMemorySessionStore, SessionRecord, SessionStore

WEB_DIR: Path = Path(__file__).resolve().parent / "web"

_KNOWN_DATASET_FILES: set[str] = set(REQUIRED_FILES) | set(OPTIONAL_FILES)

_MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


class RequestTooLargeError(ValueError):
    """Исключение при превышении лимита размера HTTP-запроса."""


class BadRequestError(ValueError):
    """Исключение при синтаксической или протокольной ошибке запроса."""


def parse_multipart_form_data(
    content_type: str,
    body: bytes,
    *,
    lang: str = "ru",
) -> tuple[dict[str, str], list[tuple[str, str, bytes]]]:
    """Разбирает тело multipart/form-data без устаревшего модуля cgi.

    Возвращает (fields, files), где files — список кортежей (field_name, filename, content_bytes).
    """
    if not content_type or "multipart/form-data" not in content_type.lower():
        raise BadRequestError(t("api.expected_multipart", lang))
    if "boundary=" not in content_type.lower():
        raise BadRequestError(t("api.missing_boundary", lang))

    header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
    message = email.parser.BytesParser(policy=email.policy.default).parsebytes(header_bytes + body)
    if not message.is_multipart():
        raise BadRequestError(t("api.invalid_multipart", lang))

    fields: dict[str, str] = {}
    files: list[tuple[str, str, bytes]] = []
    for part in message.iter_parts():
        disp = part.get("Content-Disposition", "")
        if not disp:
            continue
        field_name = part.get_param("name", header="content-disposition")
        filename = part.get_filename()
        raw_payload = part.get_payload(decode=True)
        if raw_payload is None:
            text_payload = part.get_payload()
            raw_payload = text_payload.encode("utf-8") if isinstance(text_payload, str) else b""

        if filename is not None:
            files.append((str(field_name or ""), str(filename), raw_payload))
        elif field_name is not None:
            fields[str(field_name)] = raw_payload.decode("utf-8", errors="replace")

    return fields, files


def _parse_iso_date(raw: Any, field_name: str, *, lang: str = "ru") -> date:
    """Парсит дату YYYY-MM-DD из параметра запроса."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(t("api.iso_date_required", lang, field_name=field_name))
    val = raw.strip()
    if len(val) != 10 or val[4] != "-" or val[7] != "-":
        raise ValueError(t("api.iso_date_format", lang, val=val, field_name=field_name))
    try:
        return date.fromisoformat(val)
    except ValueError as exc:
        raise ValueError(t("api.iso_date_invalid", lang, val=val, field_name=field_name)) from exc


def _parse_int_param(raw: Any, field_name: str, *, lang: str = "ru") -> int:
    """Парсит целое число из JSON или формы (исключая bool и дроби)."""
    if isinstance(raw, bool):
        raise ValueError(t("api.int_param", lang, field_name=field_name))
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return int(raw.strip())
        except ValueError as exc:
            raise ValueError(t("api.int_param", lang, field_name=field_name)) from exc
    raise ValueError(t("api.int_param", lang, field_name=field_name))


def _parse_float_param(raw: Any, field_name: str, *, lang: str = "ru") -> float:
    """Парсит вещественное число из JSON или формы."""
    if isinstance(raw, bool):
        raise ValueError(t("api.float_param", lang, field_name=field_name))
    if isinstance(raw, (int, float)):
        val = float(raw)
    elif isinstance(raw, str) and raw.strip():
        try:
            val = float(raw.strip().replace(",", "."))
        except ValueError as exc:
            raise ValueError(t("api.float_param", lang, field_name=field_name)) from exc
    else:
        raise ValueError(t("api.float_param", lang, field_name=field_name))
    if not math.isfinite(val):
        raise ValueError(t("api.finite_param", lang, field_name=field_name))
    return val


def _parse_bool_param(raw: Any, default: bool = False, *, lang: str = "ru") -> bool:
    """Парсит булев флаг из JSON или query-параметра (поддерживаются русские и казахские значения)."""
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    if isinstance(raw, str):
        low = raw.strip().lower()
        if low in {"1", "true", "yes", "да", "иә"}:
            return True
        if low in {"0", "false", "no", "нет", "жоқ", ""}:
            return False
    raise ValueError(t("api.bool_param", lang, raw=raw))


def _round_opt(val: float | None, digits: int = 4) -> float | None:
    """Округляет число для аккуратной JSON-сериализации, сохраняя None."""
    if val is None:
        return None
    return round(val, digits)


def serialize_price_delta(delta: PriceDelta | None, *, lang: str = "ru") -> dict[str, Any] | None:
    """Сериализует объект PriceDelta в JSON-совместимый словарь."""
    if delta is None:
        return None
    return {
        "base_price": round(delta.base_price, 2),
        "delta_amount": round(delta.delta_amount, 2),
        "delta_pct": round(delta.delta_pct, 2),
        "base_date": delta.base_date.isoformat() if delta.base_date else None,
        "reference": format_price_reference(delta.reference, lang),
    }


def serialize_price_analysis(pa: OfferPriceAnalysis | None, *, lang: str = "ru") -> dict[str, Any]:
    """Сериализует результаты 3 ценовых сравнений предложения."""
    if pa is None:
        return {
            "vs_prev_offer": None,
            "vs_last_invoice": None,
            "vs_best_other_supplier": None,
        }
    return {
        "vs_prev_offer": serialize_price_delta(pa.vs_prev_offer, lang=lang),
        "vs_last_invoice": serialize_price_delta(pa.vs_last_invoice, lang=lang),
        "vs_best_other_supplier": serialize_price_delta(pa.vs_best_other_supplier, lang=lang),
    }


def serialize_evaluated_offer(eo: EvaluatedOffer, *, lang: str = "ru") -> dict[str, Any]:
    """Сериализует актуальное или отклонённое предложение поставщика."""
    return {
        "supplier_code": eo.offer.supplier_code,
        "supplier_name": eo.supplier_name,
        "lead_time_days": eo.lead_time_days,
        "unit_price": round(eo.offer.unit_price, 2),
        "pack_multiple": eo.offer.pack_multiple,
        "price_date": eo.offer.price_date.isoformat(),
        "valid_from": eo.offer.valid_from.isoformat(),
        "valid_to": eo.offer.valid_to.isoformat(),
        "in_stock": eo.offer.in_stock,
        "source": format_price_reference(eo.offer.source, lang),
        "is_active": eo.is_active,
        "exclusion_reason": format_exclusion(eo.exclusion_code, eo.exclusion_params, eo.exclusion_reason, lang=lang),
        "projected_stock": round(eo.projected_stock, 4),
        "raw_need": round(eo.raw_need, 4),
        "lost_sales_qty": round(eo.lost_sales_qty, 4),
        "deficit_days": round(eo.deficit_days, 4),
        "order_qty": eo.order_qty,
        "order_cost": round(eo.order_cost, 2),
        "rounding_overage": round(eo.rounding_overage, 4),
        "is_timely": eo.is_timely,
        "price_analysis": serialize_price_analysis(eo.price_analysis, lang=lang),
    }


def serialize_plan_item(item: PlanItem, *, full: bool = False, lang: str = "ru") -> dict[str, Any]:
    """Сериализует строку плана закупок для таблицы или карточки SKU."""
    active_offers_brief = [
        {
            "supplier_code": eo.offer.supplier_code,
            "supplier_name": eo.supplier_name,
            "lead_time_days": eo.lead_time_days,
            "unit_price": round(eo.offer.unit_price, 2),
            "pack_multiple": eo.offer.pack_multiple,
            "order_qty": eo.order_qty,
            "order_cost": round(eo.order_cost, 2),
            "is_timely": eo.is_timely,
            "price_analysis": serialize_price_analysis(eo.price_analysis, lang=lang),
        }
        for eo in item.active_offers
    ]
    data: dict[str, Any] = {
        "sku_code": item.sku_code,
        "name": item.name,
        "category": item.category,
        "unit": item.unit,
        "retail_price": round(item.retail_price, 2),
        "is_active": item.is_active,
        "available_qty": round(item.available_qty, 4),
        "avg_daily_sales": round(item.avg_daily_sales, 4),
        "availability_days": item.availability_days,
        "sales_in_window": round(item.sales_in_window, 4),
        "coverage_days": _round_opt(item.coverage_days, 2),
        "stock_status": item.stock_status,
        "supplier_code": item.supplier_code,
        "supplier_name": item.supplier_name,
        "lead_time_days": item.lead_time_days,
        "unit_price": round(item.unit_price, 2) if item.unit_price is not None else None,
        "pack_multiple": item.pack_multiple,
        "price_date": item.price_date.isoformat() if item.price_date else None,
        "projected_stock": round(item.projected_stock, 4),
        "raw_need": round(item.raw_need, 4),
        "lost_sales_qty": round(item.lost_sales_qty, 4),
        "deficit_days": round(item.deficit_days, 2),
        "is_timely": item.is_timely,
        "order_qty": item.order_qty,
        "order_cost": round(item.order_cost, 2),
        "rounding_overage": round(item.rounding_overage, 4),
        "priority_rank": item.priority_rank,
        "daily_gross_profit": round(item.daily_gross_profit, 2),
        "gross_margin_pct": _round_opt(item.gross_margin_pct, 2),
        "planned_qty": item.planned_qty,
        "planned_cost": round(item.planned_cost, 2),
        "unmet_qty": item.unmet_qty,
        "unmet_cost": round(item.unmet_cost, 2),
        "post_delivery_coverage": _round_opt(item.post_delivery_coverage, 2),
        "status": item.status,
        "status_label": get_status_label(item.status, lang),
        "has_deficit_risk": item.has_deficit_risk,
        "is_overstock": item.is_overstock,
        "is_unmet_budget": item.is_unmet_budget,
        "is_no_supplier": item.is_no_supplier,
        "is_manual": item.is_manual,
        "baseline_price": round(item.baseline_price, 2) if item.baseline_price is not None else None,
        "recommendation_reason": format_reason(
            item.reason_code, item.reason_params, item.recommendation_reason, lang=lang
        ),
        "warnings": [w.to_dict(lang=lang) for w in item.warnings],
        "price_analysis": serialize_price_analysis(item.price_analysis, lang=lang),
        "active_offers_count": len(item.active_offers),
        "excluded_offers_count": len(item.excluded_offers),
        "active_offers": [serialize_evaluated_offer(eo, lang=lang) for eo in item.active_offers] if full else active_offers_brief,
    }
    if full:
        data["formula_breakdown"] = item.formula_breakdown
        data["excluded_offers"] = [serialize_evaluated_offer(eo, lang=lang) for eo in item.excluded_offers]
    return data


def _fmt_num(val: float, decimals: int = 2) -> str:
    """Форматирует число без лишних хвостовых нулей для читаемой формулы."""
    formatted = f"{val:.{decimals}f}"
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    return formatted


def build_formula_steps(
    item: PlanItem,
    dataset: Dataset,
    params: PlanParams,
    *,
    lang: str = "ru",
) -> list[dict[str, str]]:
    """Формирует пошаговую расшифровку формул с подставленными числами на выбранном языке."""
    if not item.is_active:
        return [
            {
                "title": t("formula.inactive_title", lang),
                "formula": "is_active = 0",
                "calculation": t("formula.inactive_calc", lang),
                "result": t("formula.inactive_res", lang),
            }
        ]

    steps: list[dict[str, str]] = []
    if dataset.has_daily_stocks:
        steps.append(
            {
                "title": t("formula.step1_daily_title", lang),
                "formula": "avg_daily_sales = Q_avail / D_avail",
                "calculation": (
                    t("formula.step1_daily_calc", lang, sales=_fmt_num(item.sales_in_window), days=item.availability_days)
                    if item.availability_days > 0
                    else t("formula.step1_daily_zero", lang)
                ),
                "result": t("formula.step1_res", lang, avg=_fmt_num(item.avg_daily_sales, 4), unit=item.unit),
            }
        )
    else:
        steps.append(
            {
                "title": t("formula.step1_cal_title", lang),
                "formula": "avg_daily_sales = Q_window / W",
                "calculation": t("formula.step1_cal_calc", lang, sales=_fmt_num(item.sales_in_window), days=params.history_days),
                "result": t("formula.step1_res", lang, avg=_fmt_num(item.avg_daily_sales, 4), unit=item.unit),
            }
        )

    if item.avg_daily_sales > 0.0 and item.coverage_days is not None:
        steps.append(
            {
                "title": t("formula.step2_title", lang),
                "formula": "coverage_days = available_qty / avg_daily_sales",
                "calculation": f"{_fmt_num(item.available_qty)} / {_fmt_num(item.avg_daily_sales, 4)}",
                "result": t("formula.step2_res", lang, cov=_fmt_num(item.coverage_days)),
            }
        )
    else:
        steps.append(
            {
                "title": t("formula.step2_title", lang),
                "formula": t("formula.step2_zero_expr", lang),
                "calculation": t("formula.step2_zero_calc", lang, qty=_fmt_num(item.available_qty), unit=item.unit),
                "result": get_status_label(item.status, lang),
            }
        )

    if item.supplier_code is not None and item.lead_time_days is not None and item.unit_price is not None:
        lead = item.lead_time_days
        pack = item.pack_multiple or 1
        steps.append(
            {
                "title": t("formula.step3_title", lang),
                "formula": "projected_stock = max(0, available_qty - avg_daily_sales × L)",
                "calculation": (
                    f"max(0, {_fmt_num(item.available_qty)} - {_fmt_num(item.avg_daily_sales, 4)} × {lead})"
                ),
                "result": f"{_fmt_num(item.projected_stock)} {item.unit}",
            }
        )
        steps.append(
            {
                "title": t("formula.step4_title", lang),
                "formula": "raw_need = max(0, avg_daily_sales × C - projected_stock)",
                "calculation": (
                    f"max(0, {_fmt_num(item.avg_daily_sales, 4)} × {params.coverage_period} - "
                    f"{_fmt_num(item.projected_stock)})"
                ),
                "result": f"{_fmt_num(item.raw_need)} {item.unit}",
            }
        )
        steps.append(
            {
                "title": t("formula.step5_title", lang),
                "formula": "lost_sales_qty = max(0, avg_daily_sales × L - available_qty)",
                "calculation": t(
                    "formula.step5_calc",
                    lang,
                    avg=_fmt_num(item.avg_daily_sales, 4),
                    lead=lead,
                    avail=_fmt_num(item.available_qty),
                    deficit=_fmt_num(item.deficit_days),
                ),
                "result": t("formula.step5_res", lang, lost=_fmt_num(item.lost_sales_qty), unit=item.unit),
            }
        )
        steps.append(
            {
                "title": t("formula.step6_title", lang),
                "formula": "order_qty = ceil(raw_need / M) × M; order_cost = order_qty × P",
                "calculation": t(
                    "formula.step6_calc",
                    lang,
                    raw=_fmt_num(item.raw_need),
                    pack=pack,
                    qty=item.order_qty,
                    unit=item.unit,
                    price=_fmt_num(item.unit_price),
                    overage=_fmt_num(item.rounding_overage),
                ),
                "result": f"{item.order_qty} {item.unit} ({format_money_space(item.order_cost)} ₸)",
            }
        )
        post_cov = (
            t("formula.days_val", lang, val=_fmt_num(item.post_delivery_coverage))
            if item.post_delivery_coverage is not None
            else "—"
        )
        margin_txt = f"{_fmt_num(item.gross_margin_pct)}%" if item.gross_margin_pct is not None else "—"
        steps.append(
            {
                "title": t("formula.step7_title", lang),
                "formula": "post_delivery_coverage = (projected_stock + planned_qty) / avg_daily_sales",
                "calculation": t(
                    "formula.step7_calc",
                    lang,
                    planned_qty=item.planned_qty,
                    unit=item.unit,
                    planned_cost=format_money_space(item.planned_cost),
                    unmet_qty=item.unmet_qty,
                    unmet_cost=format_money_space(item.unmet_cost),
                    profit=format_money_space(item.daily_gross_profit),
                    margin=margin_txt,
                ),
                "result": t("formula.step7_res", lang, post_cov=post_cov),
            }
        )

    return steps


def _serialize_summary_obj(summary: PlanSummary, *, lang: str = "ru") -> dict[str, Any]:
    """Преобразует PlanSummary в словарь."""
    return {
        "calc_date": summary.calc_date.isoformat(),
        "total_skus": summary.total_skus,
        "active_skus": summary.active_skus,
        "inactive_skus": summary.inactive_skus,
        "deficit_risk_skus": summary.deficit_risk_skus,
        "overstock_skus": summary.overstock_skus,
        "no_sales_skus": summary.no_sales_skus,
        "no_supplier_skus": summary.no_supplier_skus,
        "ordered_skus": summary.ordered_skus,
        "unmet_budget_skus": summary.unmet_budget_skus,
        "manual_edited_skus": summary.manual_edited_skus,
        "budget": round(summary.budget, 2),
        "total_need_cost": round(summary.total_need_cost, 2),
        "total_planned_cost": round(summary.total_planned_cost, 2),
        "remaining_budget": round(summary.remaining_budget, 2),
        "budget_exceeded": summary.budget_exceeded,
        "budget_overrun_amount": round(summary.budget_overrun_amount, 2),
        "total_unmet_qty": summary.total_unmet_qty,
        "total_unmet_cost": round(summary.total_unmet_cost, 2),
        "baseline_matched_skus": summary.baseline_matched_skus,
        "baseline_total_ordered_skus": summary.baseline_total_ordered_skus,
        "baseline_basket_cost": (
            round(summary.baseline_basket_cost, 2) if summary.baseline_basket_cost is not None else None
        ),
        "matched_planned_cost": (
            round(summary.matched_planned_cost, 2) if summary.matched_planned_cost is not None else None
        ),
        "basket_diff": round(summary.basket_diff, 2) if summary.basket_diff is not None else None,
        "warnings": [w.to_dict(lang=lang) for w in summary.warnings],
        "assumptions": list(get_assumptions(lang)),
    }


def serialize_session_overview(record: SessionRecord, *, lang: str = "ru") -> dict[str, Any]:
    """Формирует сводный ответ по сессии (сводка, параметры, тайминги и фасеты)."""
    dataset = record.dataset
    result = record.result
    params = result.params
    categories = sorted({p.category for p in dataset.products.values()})
    suppliers = [
        {
            "supplier_code": sup.supplier_code,
            "name": sup.name,
            "lead_time_days": sup.lead_time_days,
        }
        for sup in sorted(dataset.suppliers.values(), key=lambda s: s.supplier_code)
    ]
    return {
        "session_id": record.session_id,
        "lang": normalize_lang(lang),
        "dataset_name": dataset.dataset_name,
        "snapshot_date": dataset.snapshot_date.isoformat(),
        "has_daily_stocks": dataset.has_daily_stocks,
        "has_baseline_prices": dataset.has_baseline_prices,
        "has_purchase_invoices": dataset.has_purchase_invoices,
        "params": {
            "calc_date": params.calc_date.isoformat(),
            "history_days": params.history_days,
            "coverage_period": params.coverage_period,
            "budget": round(params.budget, 2),
            "overstock_days_threshold": round(params.overstock_days_threshold, 2),
            "preserve_manual_edits": params.preserve_manual_edits,
        },
        "timings": {
            "load_ms": round(result.timings.load_ms, 2),
            "calc_ms": round(result.timings.calc_ms, 2),
            "recalc_ms": round(result.timings.recalc_ms, 2),
            "export_ms": round(result.timings.export_ms, 2),
        },
        "summary": _serialize_summary_obj(result.summary, lang=lang),
        "facets": {
            "categories": categories,
            "suppliers": suppliers,
        },
    }


def _match_item_status(item: PlanItem, status_filter: str) -> bool:
    """Проверяет соответствие строки плана смысловому фильтру статуса."""
    if not status_filter or status_filter == "all":
        return True
    if status_filter == "deficit_risk":
        return item.has_deficit_risk
    if status_filter == "unmet_budget":
        return item.unmet_qty > 0
    if status_filter == "no_supplier":
        return item.is_no_supplier
    if status_filter == "overstock":
        return item.is_overstock
    if status_filter == "manual":
        return item.is_manual
    if status_filter == "ordered":
        return item.planned_qty > 0
    if status_filter == "no_sales":
        return item.is_active and item.avg_daily_sales <= 0.0
    if status_filter == "inactive":
        return not item.is_active
    return item.status == status_filter


def _sort_with_nulls_last(
    rows: list[Any],
    key_fn: Any,
    *,
    reverse: bool,
) -> list[Any]:
    """Сортирует список так, чтобы элементы с ключом None всегда оставались в конце."""
    non_null: list[tuple[Any, Any]] = []
    nulls: list[Any] = []
    for row in rows:
        k = key_fn(row)
        if k is None:
            nulls.append(row)
        else:
            non_null.append((k, row))
    non_null.sort(key=lambda pair: pair[0], reverse=reverse)
    return [pair[1] for pair in non_null] + nulls


def _item_sort_key(sort_by: str):
    """Возвращает функцию ключа сортировки для PlanItem."""
    if sort_by == "priority_rank":
        return lambda it: (it.priority_rank, it.sku_code) if it.priority_rank is not None else None
    if sort_by == "sku_code":
        return lambda it: it.sku_code
    if sort_by == "name":
        return lambda it: (it.name.lower(), it.sku_code)
    if sort_by == "category":
        return lambda it: (it.category.lower(), it.sku_code)
    if sort_by == "available_qty":
        return lambda it: it.available_qty
    if sort_by == "avg_daily_sales":
        return lambda it: it.avg_daily_sales
    if sort_by == "coverage_days":
        return lambda it: it.coverage_days
    if sort_by == "raw_need":
        return lambda it: it.raw_need
    if sort_by == "order_qty":
        return lambda it: it.order_qty
    if sort_by == "unit_price":
        return lambda it: it.unit_price
    if sort_by == "retail_price":
        return lambda it: it.retail_price
    if sort_by == "gross_margin_pct":
        return lambda it: it.gross_margin_pct
    if sort_by == "planned_qty":
        return lambda it: it.planned_qty
    if sort_by == "planned_cost":
        return lambda it: it.planned_cost
    if sort_by == "unmet_qty":
        return lambda it: it.unmet_qty
    if sort_by == "unmet_cost":
        return lambda it: it.unmet_cost
    if sort_by == "supplier_name":
        return lambda it: (it.supplier_name or "").lower() if it.supplier_name else None
    return lambda it: it.sku_code


def _price_row_sort_key(sort_by: str):
    """Возвращает функцию ключа сортировки для строки анализа цен."""
    if sort_by == "sku_name":
        return lambda r: (r["sku_name"].lower(), r["sku_code"], r["supplier_code"])
    if sort_by == "supplier_name":
        return lambda r: (r["supplier_name"].lower(), r["sku_code"])
    if sort_by == "unit_price":
        return lambda r: r["unit_price"]
    if sort_by == "prev_offer_delta":
        return lambda r: r["prev_offer_delta"]
    if sort_by == "prev_offer_delta_pct":
        return lambda r: r["prev_offer_delta_pct"]
    if sort_by == "last_invoice_delta":
        return lambda r: r["last_invoice_delta"]
    if sort_by == "last_invoice_delta_pct":
        return lambda r: r["last_invoice_delta_pct"]
    if sort_by == "best_other_delta":
        return lambda r: r["best_other_delta"]
    if sort_by == "best_other_delta_pct":
        return lambda r: r["best_other_delta_pct"]
    return lambda r: (r["sku_code"], r["supplier_code"])


class SmartZakupServer(ThreadingHTTPServer):
    """Многопоточный HTTP-сервер DraftDuken KZ с общим хранилищем сессий."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        store: SessionStore | None = None,
        max_sessions: int = 32,
        max_upload_bytes: int = 20 * 1024 * 1024,
        quiet: bool = False,
    ) -> None:
        self.store: SessionStore = store if store is not None else InMemorySessionStore(max_sessions=max_sessions)
        self.max_upload_bytes: int = max_upload_bytes
        self.quiet: bool = quiet
        super().__init__(server_address, SmartZakupRequestHandler)


class SmartZakupRequestHandler(BaseHTTPRequestHandler):
    """Обработчик HTTP-запросов для веб-интерфейса и REST API."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        server: SmartZakupServer = self.server  # type: ignore[assignment]
        if server.quiet:
            return
        try:
            super().log_message(format, *args)
        except (OSError, ValueError):
            # Защита при запуске в фоновом процессе без активной консоли/stderr
            pass

    # ------------------------------------------------------------------
    # Базовые методы отправки ответов и чтения тела
    # ------------------------------------------------------------------

    def _send_bytes(
        self,
        status: int,
        data: bytes,
        content_type: str,
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(
            status,
            body,
            "application/json; charset=utf-8",
            extra_headers={"Cache-Control": "no-store"},
        )

    def _send_error_json(self, status: int, message: str, **extra: Any) -> None:
        payload: dict[str, Any] = {"error": message}
        payload.update(extra)
        self._send_json(status, payload)

    def _cur_lang(self) -> str:
        return getattr(self, "_lang", "ru")

    def _resolve_lang(
        self,
        query: dict[str, list[str]] | None = None,
        *,
        body: dict[str, Any] | None = None,
        fields: dict[str, str] | None = None,
    ) -> str:
        raw = None
        if query and query.get("lang"):
            raw = query["lang"][0]
        if not raw and isinstance(body, dict) and isinstance(body.get("lang"), str):
            raw = body.get("lang")
        if not raw and isinstance(fields, dict) and isinstance(fields.get("lang"), str):
            raw = fields.get("lang")
        if not raw:
            raw = self.headers.get("X-Lang")
        return normalize_lang(raw)

    def _read_body_bytes(self) -> bytes:
        server: SmartZakupServer = self.server  # type: ignore[assignment]
        lang = self._cur_lang()
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise BadRequestError(t("api.missing_content_length", lang))
        try:
            length = int(raw_len.strip())
        except ValueError as exc:
            raise BadRequestError(t("api.invalid_content_length", lang)) from exc
        if length < 0:
            raise BadRequestError(t("api.negative_content_length", lang))
        if length > server.max_upload_bytes:
            limit_mb = server.max_upload_bytes / (1024 * 1024)
            raise RequestTooLargeError(
                t(
                    "api.payload_too_large",
                    lang,
                    length=length,
                    limit=server.max_upload_bytes,
                    limit_mb=f"{limit_mb:.1f}",
                )
            )
        if length == 0:
            return b""
        data = self.rfile.read(length)
        if len(data) != length:
            raise BadRequestError(t("api.incomplete_body", lang))
        return data

    def _read_json_body(self) -> dict[str, Any]:
        lang = self._cur_lang()
        raw = self._read_body_bytes()
        if not raw:
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BadRequestError(t("api.invalid_json", lang, exc=exc)) from exc
        if not isinstance(parsed, dict):
            raise BadRequestError(t("api.json_must_be_object", lang))
        return parsed

    def _require_session(self, session_id: str, *, lang: str | None = None) -> SessionRecord | None:
        server: SmartZakupServer = self.server  # type: ignore[assignment]
        eff_lang = lang or self._cur_lang()
        record = server.store.get_session(session_id)
        if record is None:
            self._send_error_json(
                HTTPStatus.NOT_FOUND,
                t("api.session_not_found", eff_lang, session_id=session_id),
            )
            return None
        return record

    # ------------------------------------------------------------------
    # Диспетчеризация маршрутов
    # ------------------------------------------------------------------

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_HEAD(self) -> None:
        self._dispatch("HEAD")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def _dispatch(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        self._lang = self._resolve_lang(query)

        try:
            if not path.startswith("/api/"):
                if method in {"GET", "HEAD"}:
                    self._serve_static(path)
                else:
                    self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, t("api.method_not_allowed_static", self._lang))
                return

            segments = [s for s in path.split("/") if s]
            # Ожидается префикс ["api", ...]
            if segments == ["api", "presets"] and method == "GET":
                self._handle_list_presets(query)
                return

            if segments == ["api", "sessions", "preset"] and method == "POST":
                self._handle_create_preset_session(query)
                return

            if segments == ["api", "sessions", "upload"] and method == "POST":
                self._handle_upload_session(query)
                return

            # Маршруты вида /api/sessions/{id}/...
            if len(segments) >= 4 and segments[0] == "api" and segments[1] == "sessions":
                session_id = urllib.parse.unquote(segments[2])
                action = segments[3]

                if len(segments) == 4 and action == "recalculate" and method == "POST":
                    self._handle_recalculate(session_id, query)
                    return
                if len(segments) == 4 and action == "summary" and method == "GET":
                    self._handle_summary(session_id, query)
                    return
                if len(segments) == 4 and action == "items" and method == "GET":
                    self._handle_items_list(session_id, query)
                    return
                if len(segments) == 5 and action == "items":
                    sku_code = urllib.parse.unquote(segments[4])
                    if method == "GET":
                        self._handle_item_detail(session_id, sku_code, query)
                        return
                    if method == "PATCH":
                        self._handle_item_patch(session_id, sku_code, query)
                        return
                if len(segments) == 4 and action == "price-analysis" and method == "GET":
                    self._handle_price_analysis(session_id, query)
                    return
                if len(segments) == 4 and action == "orders" and method == "GET":
                    self._handle_orders(session_id, query)
                    return
                if len(segments) == 6 and action == "export" and segments[4] == "supplier" and method == "GET":
                    code_part = urllib.parse.unquote(segments[5])
                    if code_part.lower().endswith(".csv"):
                        supplier_code = code_part[:-4]
                        self._handle_export_supplier_csv(session_id, supplier_code, query)
                        return
                if len(segments) == 5 and action == "export" and segments[4] == "all.zip" and method == "GET":
                    self._handle_export_all_zip(session_id, query)
                    return

            self._send_error_json(HTTPStatus.NOT_FOUND, t("api.route_not_found", self._lang, path=path))
        except RequestTooLargeError as exc:
            self._send_error_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, str(exc))
        except BadRequestError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:  # noqa: BLE001 — возвращаем понятный JSON вместо обрыва соединения
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, t("api.internal_error", self._lang, exc=exc))

    # ------------------------------------------------------------------
    # Раздача статики
    # ------------------------------------------------------------------

    def _serve_static(self, url_path: str) -> None:
        lang = self._cur_lang()
        raw_rel = url_path.lstrip("/")
        if not raw_rel:
            raw_rel = "index.html"

        # Блокируем явные попытки выхода за пределы каталога веб-интерфейса
        unquoted = urllib.parse.unquote(raw_rel)
        if ".." in Path(unquoted).parts or unquoted.startswith("/") or "\\" in unquoted:
            self._send_error_json(HTTPStatus.FORBIDDEN, t("api.forbidden_static", lang))
            return

        web_root = WEB_DIR.resolve()
        candidate = (web_root / unquoted).resolve()
        try:
            is_inside = candidate.is_relative_to(web_root)
        except ValueError:
            is_inside = False
        if not is_inside:
            self._send_error_json(HTTPStatus.FORBIDDEN, t("api.forbidden_static", lang))
            return

        if not candidate.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, t("api.static_not_found", lang, url_path=url_path))
            return

        content_type = _MIME_TYPES.get(candidate.suffix.lower(), "application/octet-stream")
        self._send_bytes(
            HTTPStatus.OK,
            candidate.read_bytes(),
            content_type,
            extra_headers={"Cache-Control": "no-cache"},
        )

    # ------------------------------------------------------------------
    # Обработчики API
    # ------------------------------------------------------------------

    def _handle_list_presets(self, query: dict[str, list[str]]) -> None:
        lang = self._resolve_lang(query)
        presets = []
        for p in list_presets():
            title, description = get_preset_texts(p.name, lang)
            presets.append(
                {
                    "name": p.name,
                    "title": title,
                    "description": description,
                    "sku_count": p.sku_count,
                    "supplier_count": p.supplier_count,
                    "history_days": p.history_days,
                    "coverage_period": p.coverage_period,
                    "default_budget": p.default_budget,
                    "calc_date": p.calc_date.isoformat(),
                    "has_daily_stocks": p.has_daily_stocks,
                    "has_baseline_prices": p.has_baseline_prices,
                    "has_purchase_invoices": p.has_purchase_invoices,
                }
            )
        self._send_json(HTTPStatus.OK, {"presets": presets, "lang": lang})

    def _handle_create_preset_session(self, query: dict[str, list[str]]) -> None:
        server: SmartZakupServer = self.server  # type: ignore[assignment]
        body = self._read_json_body()
        lang = self._resolve_lang(query, body=body)
        preset_name = body.get("preset")
        if not isinstance(preset_name, str) or not preset_name.strip():
            raise BadRequestError(t("api.preset_required", lang))
        try:
            info = get_preset_info(preset_name.strip(), lang=lang)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        try:
            calc_date = (
                _parse_iso_date(body["calc_date"], "calc_date", lang=lang)
                if body.get("calc_date")
                else info.calc_date
            )
            history_days = (
                _parse_int_param(body["history_days"], "history_days", lang=lang)
                if body.get("history_days") is not None
                else info.history_days
            )
            coverage_period = (
                _parse_int_param(body["coverage_period"], "coverage_period", lang=lang)
                if body.get("coverage_period") is not None
                else info.coverage_period
            )
            budget = (
                _parse_float_param(body["budget"], "budget", lang=lang)
                if body.get("budget") is not None
                else info.default_budget
            )
            overstock_days = (
                _parse_float_param(body["overstock_days_threshold"], "overstock_days_threshold", lang=lang)
                if body.get("overstock_days_threshold") is not None
                else 30.0
            )
            params = build_plan_params(
                calc_date=calc_date,
                history_days=history_days,
                coverage_period=coverage_period,
                budget=budget,
                overstock_days_threshold=overstock_days,
                lang=lang,
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc))
            return

        t0 = time.perf_counter()
        _, files = generate_preset(info.name)
        try:
            dataset = load_dataset(files, calc_date=calc_date, dataset_name=info.name, lang=lang)
        except ValidationError as exc:
            self._send_error_json(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                str(exc),
                issues=[issue.to_dict() for issue in exc.issues],
            )
            return
        load_ms = (time.perf_counter() - t0) * 1000.0

        record = server.store.create_session(dataset, params, load_ms=load_ms)
        payload = serialize_session_overview(record, lang=lang)
        payload["preset"] = info.name
        self._send_json(HTTPStatus.CREATED, payload)

    def _handle_upload_session(self, query: dict[str, list[str]]) -> None:
        server: SmartZakupServer = self.server  # type: ignore[assignment]
        lang = self._resolve_lang(query)
        raw_body = self._read_body_bytes()
        content_type = self.headers.get("Content-Type", "")

        files: dict[str, bytes | str] = {}
        extra_offers: list[tuple[str, bytes | str]] = []
        raw_params: dict[str, Any] = {}
        dataset_name = "uploaded"

        if "multipart/form-data" in content_type.lower():
            fields, uploaded_files = parse_multipart_form_data(content_type, raw_body, lang=lang)
            lang = self._resolve_lang(query, fields=fields)
            raw_params.update(fields)
            if fields.get("dataset_name"):
                dataset_name = fields["dataset_name"].strip() or "uploaded"

            for field_name, filename, content in uploaded_files:
                base = Path(filename or field_name).name.strip()
                lname = base.lower()
                if not lname:
                    continue
                if lname in _KNOWN_DATASET_FILES:
                    files[lname] = content
                elif lname.startswith("supplier_offers") and lname != "supplier_offers.csv":
                    extra_offers.append((base, content))
                else:
                    # Если имя поля формы соответствует известной таблице — используем его
                    field_norm = Path(field_name).name.strip().lower()
                    if field_norm in _KNOWN_DATASET_FILES:
                        files[field_norm] = content
                    else:
                        files[lname] = content
        else:
            if not raw_body:
                raise BadRequestError(t("api.upload_empty", lang))
            try:
                body = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise BadRequestError(t("api.upload_invalid_json", lang, exc=exc)) from exc
            if not isinstance(body, dict):
                raise BadRequestError(t("api.upload_json_object", lang))
            lang = self._resolve_lang(query, body=body)

            raw_files = body.get("files")
            if not isinstance(raw_files, dict) or not raw_files:
                raise BadRequestError(t("api.upload_files_required", lang))

            for raw_name, content in raw_files.items():
                if not isinstance(raw_name, str) or not isinstance(content, str):
                    raise BadRequestError(t("api.upload_files_str", lang))
                base = Path(raw_name).name.strip()
                lname = base.lower()
                if lname.startswith("supplier_offers") and lname != "supplier_offers.csv":
                    extra_offers.append((base, content))
                else:
                    files[raw_name] = content

            raw_extra = body.get("extra_offer_files")
            if isinstance(raw_extra, dict):
                for fname, fcontent in raw_extra.items():
                    if not isinstance(fname, str) or not isinstance(fcontent, str):
                        raise BadRequestError(t("api.upload_extra_str", lang))
                    extra_offers.append((fname, fcontent))
            elif isinstance(raw_extra, list):
                for item in raw_extra:
                    if (
                        isinstance(item, (list, tuple))
                        and len(item) == 2
                        and isinstance(item[0], str)
                        and isinstance(item[1], str)
                    ):
                        extra_offers.append((item[0], item[1]))
                    else:
                        raise BadRequestError(t("api.upload_extra_format", lang))

            for key in ("calc_date", "history_days", "coverage_period", "budget", "overstock_days_threshold"):
                if key in body:
                    raw_params[key] = body[key]
            if isinstance(body.get("dataset_name"), str) and body["dataset_name"].strip():
                dataset_name = body["dataset_name"].strip()

        try:
            raw_calc_date = raw_params.get("calc_date")
            calc_date = (
                _parse_iso_date(raw_calc_date, "calc_date", lang=lang)
                if raw_calc_date not in (None, "")
                else None
            )
            history_days = (
                _parse_int_param(raw_params["history_days"], "history_days", lang=lang)
                if raw_params.get("history_days") not in (None, "")
                else 30
            )
            coverage_period = (
                _parse_int_param(raw_params["coverage_period"], "coverage_period", lang=lang)
                if raw_params.get("coverage_period") not in (None, "")
                else 4
            )
            budget = (
                _parse_float_param(raw_params["budget"], "budget", lang=lang)
                if raw_params.get("budget") not in (None, "")
                else 0.0
            )
            overstock_days = (
                _parse_float_param(raw_params["overstock_days_threshold"], "overstock_days_threshold", lang=lang)
                if raw_params.get("overstock_days_threshold") not in (None, "")
                else 30.0
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc))
            return

        t0 = time.perf_counter()
        try:
            dataset = load_dataset(
                files,
                calc_date=calc_date,
                extra_offer_files=extra_offers or None,
                dataset_name=dataset_name,
                lang=lang,
            )
        except ValidationError as exc:
            self._send_error_json(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                str(exc),
                issues=[issue.to_dict() for issue in exc.issues],
            )
            return
        load_ms = (time.perf_counter() - t0) * 1000.0

        effective_calc_date = calc_date if calc_date is not None else dataset.snapshot_date
        try:
            params = build_plan_params(
                calc_date=effective_calc_date,
                history_days=history_days,
                coverage_period=coverage_period,
                budget=budget,
                overstock_days_threshold=overstock_days,
                lang=lang,
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc))
            return

        record = server.store.create_session(dataset, params, load_ms=load_ms)
        self._send_json(HTTPStatus.CREATED, serialize_session_overview(record, lang=lang))

    def _handle_recalculate(self, session_id: str, query: dict[str, list[str]]) -> None:
        server: SmartZakupServer = self.server  # type: ignore[assignment]
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return
        body = self._read_json_body()
        lang = self._resolve_lang(query, body=body)
        cur = record.result.params

        try:
            calc_date = (
                _parse_iso_date(body["calc_date"], "calc_date", lang=lang)
                if body.get("calc_date")
                else cur.calc_date
            )
            history_days = (
                _parse_int_param(body["history_days"], "history_days", lang=lang)
                if body.get("history_days") is not None
                else cur.history_days
            )
            coverage_period = (
                _parse_int_param(body["coverage_period"], "coverage_period", lang=lang)
                if body.get("coverage_period") is not None
                else cur.coverage_period
            )
            budget = (
                _parse_float_param(body["budget"], "budget", lang=lang)
                if body.get("budget") is not None
                else cur.budget
            )
            overstock_days = (
                _parse_float_param(body["overstock_days_threshold"], "overstock_days_threshold", lang=lang)
                if body.get("overstock_days_threshold") is not None
                else cur.overstock_days_threshold
            )
            preserve_manual = _parse_bool_param(body.get("preserve_manual_edits"), cur.preserve_manual_edits, lang=lang)
            new_params = build_plan_params(
                calc_date=calc_date,
                history_days=history_days,
                coverage_period=coverage_period,
                budget=budget,
                overstock_days_threshold=overstock_days,
                preserve_manual_edits=preserve_manual,
                lang=lang,
            )
        except ValueError as exc:
            self._send_error_json(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc))
            return

        updated = server.store.recalculate_session(session_id, new_params, lang=lang)
        self._send_json(HTTPStatus.OK, serialize_session_overview(updated, lang=lang))

    def _handle_summary(self, session_id: str, query: dict[str, list[str]]) -> None:
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return
        self._send_json(HTTPStatus.OK, serialize_session_overview(record, lang=lang))

    def _handle_items_list(self, session_id: str, query: dict[str, list[str]]) -> None:
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return

        def _q(name: str, default: str = "") -> str:
            vals = query.get(name)
            return vals[0].strip() if vals else default

        try:
            page = max(1, int(_q("page", "1")))
            page_size = min(200, max(1, int(_q("page_size", "50"))))
        except ValueError as exc:
            raise BadRequestError(t("api.page_params_int", lang)) from exc

        search = _q("search").lower()
        category = _q("category")
        supplier = _q("supplier")
        status_filter = _q("status")
        sort_by = _q("sort_by", "priority_rank")
        sort_dir = _q("sort_dir", "asc").lower()
        reverse = sort_dir == "desc"

        filtered = [
            item
            for item in record.result.items
            if (not search or search in item.sku_code.lower() or search in item.name.lower())
            and (not category or item.category == category)
            and (not supplier or item.supplier_code == supplier)
            and _match_item_status(item, status_filter)
        ]

        sorted_items = _sort_with_nulls_last(filtered, _item_sort_key(sort_by), reverse=reverse)
        total = len(sorted_items)
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        if page > total_pages:
            page = total_pages
        start = (page - 1) * page_size
        page_items = sorted_items[start : start + page_size]

        self._send_json(
            HTTPStatus.OK,
            {
                "items": [serialize_plan_item(it, full=False, lang=lang) for it in page_items],
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "lang": lang,
            },
        )

    def _handle_item_detail(self, session_id: str, sku_code: str, query: dict[str, list[str]]) -> None:
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return
        item = record.result.items_by_sku.get(sku_code)
        if item is None:
            self._send_error_json(HTTPStatus.NOT_FOUND, t("manual.sku_not_found", lang, sku_code=sku_code))
            return

        dataset = record.dataset
        params = record.result.params

        raw_offers = dataset.offers_by_sku.get(sku_code, [])
        price_history = [
            {
                "price_date": off.price_date.isoformat(),
                "supplier_code": off.supplier_code,
                "supplier_name": dataset.suppliers[off.supplier_code].name,
                "unit_price": round(off.unit_price, 2),
                "pack_multiple": off.pack_multiple,
                "valid_from": off.valid_from.isoformat(),
                "valid_to": off.valid_to.isoformat(),
                "in_stock": off.in_stock,
                "source": format_price_reference(off.source, lang),
            }
            for off in sorted(raw_offers, key=lambda o: (o.price_date, o.supplier_code), reverse=True)
        ]

        inv_rows: list[dict[str, Any]] = []
        for (sup_code, inv_sku), inv_list in dataset.invoices_by_pair.items():
            if inv_sku != sku_code:
                continue
            sup_name = dataset.suppliers[sup_code].name
            for inv in inv_list:
                inv_rows.append(
                    {
                        "invoice_date": inv.invoice_date.isoformat(),
                        "supplier_code": sup_code,
                        "supplier_name": sup_name,
                        "unit_price": round(inv.unit_price, 2),
                        "qty": round(inv.qty, 4) if inv.qty is not None else None,
                        "invoice_no": inv.invoice_no,
                        "used_in_calc": inv.invoice_date <= params.calc_date,
                    }
                )
        inv_rows.sort(key=lambda r: (r["invoice_date"], r["supplier_code"]), reverse=True)

        self._send_json(
            HTTPStatus.OK,
            {
                "lang": lang,
                "item": serialize_plan_item(item, full=True, lang=lang),
                "formula_steps": build_formula_steps(item, dataset, params, lang=lang),
                "active_offers": [serialize_evaluated_offer(eo, lang=lang) for eo in item.active_offers],
                "excluded_offers": [serialize_evaluated_offer(eo, lang=lang) for eo in item.excluded_offers],
                "price_history": price_history,
                "invoice_history": inv_rows,
            },
        )

    def _handle_item_patch(self, session_id: str, sku_code: str, query: dict[str, list[str]]) -> None:
        server: SmartZakupServer = self.server  # type: ignore[assignment]
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return
        existing = record.result.items_by_sku.get(sku_code)
        if existing is None:
            self._send_error_json(HTTPStatus.NOT_FOUND, t("manual.sku_not_found", lang, sku_code=sku_code))
            return

        body = self._read_json_body()
        lang = self._resolve_lang(query, body=body)
        has_supplier = "supplier_code" in body and body["supplier_code"] is not None
        has_qty = "planned_qty" in body and body["planned_qty"] is not None
        if not has_supplier and not has_qty:
            raise BadRequestError(t("api.patch_missing_fields", lang))

        supplier_code: str | None = None
        if has_supplier:
            if not isinstance(body["supplier_code"], str) or not body["supplier_code"].strip():
                self._send_error_json(HTTPStatus.UNPROCESSABLE_ENTITY, t("api.patch_supplier_str", lang))
                return
            supplier_code = body["supplier_code"].strip()

        # Определяем кратность для информативного сообщения об ошибке при 422
        effective_pack = existing.pack_multiple
        if supplier_code is not None:
            for cand in existing.active_offers:
                if cand.offer.supplier_code == supplier_code:
                    effective_pack = cand.offer.pack_multiple
                    break

        planned_qty: int | None = None
        if has_qty:
            raw_qty = body["planned_qty"]
            if isinstance(raw_qty, bool) or not isinstance(raw_qty, int):
                self._send_error_json(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    t("manual.invalid_qty", lang),
                    pack_multiple=effective_pack,
                )
                return
            planned_qty = raw_qty

        try:
            updated_item, _ = server.store.apply_manual_override(
                session_id,
                sku_code,
                supplier_code=supplier_code,
                planned_qty=planned_qty,
                lang=lang,
            )
        except ValueError as exc:
            self._send_error_json(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                str(exc),
                pack_multiple=effective_pack,
            )
            return

        refreshed_record = server.store.get_session(session_id)
        assert refreshed_record is not None
        self._send_json(
            HTTPStatus.OK,
            {
                "item": serialize_plan_item(updated_item, full=False, lang=lang),
                **serialize_session_overview(refreshed_record, lang=lang),
            },
        )

    def _handle_price_analysis(self, session_id: str, query: dict[str, list[str]]) -> None:
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return

        def _q(name: str, default: str = "") -> str:
            vals = query.get(name)
            return vals[0].strip() if vals else default

        try:
            page = max(1, int(_q("page", "1")))
            page_size = min(200, max(1, int(_q("page_size", "50"))))
            only_selected = _parse_bool_param(_q("only_selected", "0"), False, lang=lang)
        except ValueError as exc:
            raise BadRequestError(t("api.price_filter_invalid", lang, exc=exc)) from exc

        search = _q("search").lower()
        supplier = _q("supplier")
        mode = _q("filter", "all")
        sort_by = _q("sort_by", "sku_code")
        sort_dir = _q("sort_dir", "asc").lower()
        reverse = sort_dir == "desc"

        all_rows = build_price_analysis_rows(record.result)
        stats = {
            "total_rows": len(all_rows),
            "price_up_count": sum(
                1 for r in all_rows if r["prev_offer_delta"] is not None and r["prev_offer_delta"] > EPSILON
            ),
            "price_down_count": sum(
                1 for r in all_rows if r["prev_offer_delta"] is not None and r["prev_offer_delta"] < -EPSILON
            ),
            "with_invoice_count": sum(1 for r in all_rows if r["last_invoice_delta"] is not None),
            "with_spread_count": sum(
                1 for r in all_rows if r["best_other_delta"] is not None and abs(r["best_other_delta"]) > EPSILON
            ),
        }

        filtered: list[dict[str, Any]] = []
        for r in all_rows:
            if search:
                hay = f"{r['sku_code']} {r['sku_name']} {r['supplier_code']} {r['supplier_name']}".lower()
                if search not in hay:
                    continue
            if supplier and r["supplier_code"] != supplier:
                continue
            if only_selected and not r["is_selected"]:
                continue
            if mode == "price_up" and not (r["prev_offer_delta"] is not None and r["prev_offer_delta"] > EPSILON):
                continue
            if mode == "price_down" and not (r["prev_offer_delta"] is not None and r["prev_offer_delta"] < -EPSILON):
                continue
            if mode == "vs_invoice" and r["last_invoice_delta"] is None:
                continue
            if mode == "spread" and not (r["best_other_delta"] is not None and abs(r["best_other_delta"]) > EPSILON):
                continue
            filtered.append(r)

        sorted_rows = _sort_with_nulls_last(filtered, _price_row_sort_key(sort_by), reverse=reverse)
        total = len(sorted_rows)
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        if page > total_pages:
            page = total_pages
        start = (page - 1) * page_size
        page_rows = sorted_rows[start : start + page_size]

        self._send_json(
            HTTPStatus.OK,
            {
                "items": page_rows,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "stats": stats,
                "lang": lang,
            },
        )

    def _handle_orders(self, session_id: str, query: dict[str, list[str]]) -> None:
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return

        lang_suffix = f"?lang={lang}" if lang != "ru" else ""
        raw_orders = build_supplier_orders(record.result)
        orders_payload = []
        total_items = 0
        total_qty = 0
        total_cost = 0.0

        for order in raw_orders:
            sup_code = order["supplier_code"]
            sup_items = order["items"]
            total_items += order["items_count"]
            total_qty += order["total_qty"]
            total_cost += order["total_cost"]
            orders_payload.append(
                {
                    "supplier_code": sup_code,
                    "supplier_name": order["supplier_name"],
                    "lead_time_days": order["lead_time_days"],
                    "items_count": order["items_count"],
                    "total_qty": order["total_qty"],
                    "total_cost": round(order["total_cost"], 2),
                    "csv_url": f"/api/sessions/{urllib.parse.quote(session_id)}/export/supplier/{urllib.parse.quote(sup_code)}.csv{lang_suffix}",
                    "items": [
                        {
                            "sku_code": it.sku_code,
                            "name": it.name,
                            "unit": it.unit,
                            "planned_qty": it.planned_qty,
                            "unit_price": round(it.unit_price or 0.0, 2),
                            "planned_cost": round(it.planned_cost, 2),
                            "is_manual": it.is_manual,
                        }
                        for it in sup_items
                    ],
                }
            )

        self._send_json(
            HTTPStatus.OK,
            {
                "orders": orders_payload,
                "total_suppliers": len(orders_payload),
                "total_items": total_items,
                "total_qty": total_qty,
                "total_cost": round(total_cost, 2),
                "zip_url": f"/api/sessions/{urllib.parse.quote(session_id)}/export/all.zip{lang_suffix}",
                "lang": lang,
            },
        )

    def _handle_export_supplier_csv(
        self,
        session_id: str,
        supplier_code: str,
        query: dict[str, list[str]],
    ) -> None:
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return
        try:
            filename, content = export_supplier_order_csv(record.result, supplier_code, lang=lang)
        except ValueError as exc:
            self._send_error_json(HTTPStatus.NOT_FOUND, str(exc))
            return

        quoted_name = urllib.parse.quote(filename)
        self._send_bytes(
            HTTPStatus.OK,
            content,
            "text/csv; charset=utf-8",
            extra_headers={
                "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quoted_name}",
                "Cache-Control": "no-store",
            },
        )

    def _handle_export_all_zip(self, session_id: str, query: dict[str, list[str]]) -> None:
        lang = self._resolve_lang(query)
        record = self._require_session(session_id, lang=lang)
        if record is None:
            return
        t0 = time.perf_counter()
        filename, content = export_all_orders_zip(record.result, lang=lang)
        record.result.timings.export_ms = (time.perf_counter() - t0) * 1000.0

        quoted_name = urllib.parse.quote(filename)
        self._send_bytes(
            HTTPStatus.OK,
            content,
            "application/zip",
            extra_headers={
                "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quoted_name}",
                "Cache-Control": "no-store",
            },
        )


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    store: SessionStore | None = None,
    max_sessions: int = 32,
    max_upload_bytes: int = 20 * 1024 * 1024,
    quiet: bool = False,
) -> SmartZakupServer:
    """Создаёт экземпляр HTTP-сервера DraftDuken KZ без немедленного запуска цикла."""
    return SmartZakupServer(
        (host, port),
        store=store,
        max_sessions=max_sessions,
        max_upload_bytes=max_upload_bytes,
        quiet=quiet,
    )


def run_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    max_sessions: int = 32,
    max_upload_bytes: int = 20 * 1024 * 1024,
) -> None:
    """Запускает HTTP-сервер DraftDuken KZ и обслуживает запросы до остановки."""
    server = create_server(
        host,
        port,
        max_sessions=max_sessions,
        max_upload_bytes=max_upload_bytes,
    )
    actual_host, actual_port = server.server_address[:2]
    print(f"DraftDuken KZ запущен: http://{actual_host}:{actual_port}")
    try:
        server.serve_forever()
    finally:
        server.server_close()
