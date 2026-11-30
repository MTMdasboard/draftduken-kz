"""Изолированный слой хранения сессий расчёта (интерфейс SessionStore и InMemorySessionStore)."""

from __future__ import annotations

import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .engine.budget import apply_manual_override as engine_apply_manual_override
from .engine.budget import build_plan
from .i18n import t
from .models import Dataset, PlanItem, PlanParams, PlanResult, PlanSummary


@dataclass(slots=True)
class SessionRecord:
    """Активная сессия пользователя с загруженным набором данных и планом."""

    session_id: str
    dataset: Dataset
    result: PlanResult
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class SessionStore(ABC):
    """Абстрактный интерфейс хранилища сессий (задел под переход на БД)."""

    @abstractmethod
    def create_session(
        self,
        dataset: Dataset,
        params: PlanParams,
        *,
        load_ms: float = 0.0,
    ) -> SessionRecord:
        """Создаёт новую сессию и выполняет первичный расчёт плана."""

    @abstractmethod
    def get_session(self, session_id: str) -> SessionRecord | None:
        """Возвращает сессию по идентификатору или None, если она не найдена."""

    @abstractmethod
    def recalculate_session(
        self,
        session_id: str,
        params: PlanParams,
        *,
        lang: str = "ru",
    ) -> SessionRecord:
        """Пересчитывает план существующей сессии с новыми параметрами."""

    @abstractmethod
    def apply_manual_override(
        self,
        session_id: str,
        sku_code: str,
        *,
        supplier_code: str | None = None,
        planned_qty: int | None = None,
        lang: str = "ru",
    ) -> tuple[PlanItem, PlanSummary]:
        """Применяет ручную правку позиции в сессии."""

    @abstractmethod
    def delete_session(self, session_id: str) -> bool:
        """Удаляет сессию по идентификатору."""

    @abstractmethod
    def list_session_ids(self) -> list[str]:
        """Возвращает список идентификаторов активных сессий."""


class InMemorySessionStore(SessionStore):
    """Потокобезопасное хранилище сессий в памяти с LRU-вытеснением."""

    def __init__(self, max_sessions: int = 32) -> None:
        if max_sessions < 1:
            raise ValueError(t("storage.invalid_max_sessions"))
        self._max_sessions = max_sessions
        self._sessions: OrderedDict[str, SessionRecord] = OrderedDict()
        self._lock = threading.RLock()

    def create_session(
        self,
        dataset: Dataset,
        params: PlanParams,
        *,
        load_ms: float = 0.0,
    ) -> SessionRecord:
        t0 = time.perf_counter()
        result = build_plan(dataset, params)
        calc_ms = (time.perf_counter() - t0) * 1000.0
        result.timings.load_ms = load_ms
        result.timings.calc_ms = calc_ms

        session_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        record = SessionRecord(
            session_id=session_id,
            dataset=dataset,
            result=result,
            created_at=now,
            updated_at=now,
        )

        with self._lock:
            self._sessions[session_id] = record
            self._sessions.move_to_end(session_id)
            while len(self._sessions) > self._max_sessions:
                self._sessions.popitem(last=False)
        return record

    def get_session(self, session_id: str) -> SessionRecord | None:
        with self._lock:
            record = self._sessions.get(session_id)
            if record is not None:
                self._sessions.move_to_end(session_id)
            return record

    def recalculate_session(
        self,
        session_id: str,
        params: PlanParams,
        *,
        lang: str = "ru",
    ) -> SessionRecord:
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                raise KeyError(t("storage.session_not_found", lang, session_id=session_id))

            prev_overrides = record.result.manual_overrides if params.preserve_manual_edits else None
            t0 = time.perf_counter()
            new_result = build_plan(record.dataset, params, previous_overrides=prev_overrides, lang=lang)
            recalc_ms = (time.perf_counter() - t0) * 1000.0

            new_result.timings.load_ms = record.result.timings.load_ms
            new_result.timings.calc_ms = record.result.timings.calc_ms
            new_result.timings.recalc_ms = recalc_ms

            record.result = new_result
            record.updated_at = datetime.now(timezone.utc)
            self._sessions.move_to_end(session_id)
            return record

    def apply_manual_override(
        self,
        session_id: str,
        sku_code: str,
        *,
        supplier_code: str | None = None,
        planned_qty: int | None = None,
        lang: str = "ru",
    ) -> tuple[PlanItem, PlanSummary]:
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                raise KeyError(t("storage.session_not_found", lang, session_id=session_id))
            item, summary = engine_apply_manual_override(
                record.result,
                record.dataset,
                sku_code,
                supplier_code=supplier_code,
                planned_qty=planned_qty,
                lang=lang,
            )
            record.updated_at = datetime.now(timezone.utc)
            self._sessions.move_to_end(session_id)
            return item, summary

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def list_session_ids(self) -> list[str]:
        with self._lock:
            return list(self._sessions.keys())
