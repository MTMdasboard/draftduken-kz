"""Пакет SmartZakup KZ: сквозной расчёт плана закупок и публичный API ядра."""

from __future__ import annotations

import time
from datetime import date
from typing import Mapping, Sequence

from .engine.budget import apply_manual_override, build_plan
from .i18n import normalize_lang
from .loaders import load_dataset, load_dataset_from_dir
from .models import (
    EPSILON,
    MVP_ASSUMPTIONS,
    Dataset,
    PlanItem,
    PlanParams,
    PlanResult,
    PlanSummary,
    PlanTimings,
    ValidationError,
    ValidationIssue,
    WarningMessage,
)
from .storage import InMemorySessionStore, SessionRecord, SessionStore


def calculate_plan(dataset: Dataset, params: PlanParams) -> PlanResult:
    """Рассчитывает план закупок по уже загруженному набору данных."""
    t0 = time.perf_counter()
    result = build_plan(dataset, params)
    result.timings.calc_ms = (time.perf_counter() - t0) * 1000.0
    return result


def recalculate_plan(
    dataset: Dataset,
    previous_result: PlanResult,
    new_params: PlanParams,
    *,
    lang: str = "ru",
) -> PlanResult:
    """Пересчитывает план при изменении параметров без повторного парсинга CSV."""
    prev_overrides = previous_result.manual_overrides if new_params.preserve_manual_edits else None
    t0 = time.perf_counter()
    result = build_plan(dataset, new_params, previous_overrides=prev_overrides, lang=lang)
    recalc_ms = (time.perf_counter() - t0) * 1000.0
    result.timings.load_ms = previous_result.timings.load_ms
    result.timings.calc_ms = previous_result.timings.calc_ms
    result.timings.recalc_ms = recalc_ms
    return result


def run_plan(
    files: Mapping[str, bytes | str],
    *,
    calc_date: date | None = None,
    history_days: int = 30,
    coverage_period: int = 4,
    budget: float = 0.0,
    overstock_days_threshold: float = 30.0,
    extra_offer_files: Sequence[tuple[str, bytes | str]] | Mapping[str, bytes | str] | None = None,
    dataset_name: str = "uploaded",
    lang: str = "ru",
) -> PlanResult:
    """Сквозная точка входа: загрузка/валидация CSV и расчёт плана закупок."""
    t_load = time.perf_counter()
    dataset = load_dataset(
        files,
        calc_date=calc_date,
        extra_offer_files=extra_offer_files,
        dataset_name=dataset_name,
        lang=lang,
    )
    load_ms = (time.perf_counter() - t_load) * 1000.0

    effective_date = calc_date if calc_date is not None else dataset.snapshot_date
    params = PlanParams(
        calc_date=effective_date,
        history_days=history_days,
        coverage_period=coverage_period,
        budget=budget,
        overstock_days_threshold=overstock_days_threshold,
    )

    t_calc = time.perf_counter()
    result = build_plan(dataset, params, lang=lang)
    calc_ms = (time.perf_counter() - t_calc) * 1000.0
    result.timings = PlanTimings(load_ms=load_ms, calc_ms=calc_ms)
    return result


__all__ = [
    "EPSILON",
    "MVP_ASSUMPTIONS",
    "Dataset",
    "InMemorySessionStore",
    "PlanItem",
    "PlanParams",
    "PlanResult",
    "PlanSummary",
    "PlanTimings",
    "SessionRecord",
    "SessionStore",
    "ValidationError",
    "ValidationIssue",
    "WarningMessage",
    "apply_manual_override",
    "calculate_plan",
    "load_dataset",
    "load_dataset_from_dir",
    "normalize_lang",
    "recalculate_plan",
    "run_plan",
]
