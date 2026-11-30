"""Точка входа для запуска HTTP-сервера DraftDuken KZ через python -m smartzakup."""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_MAX_SESSIONS = 32
DEFAULT_MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 МБ


@dataclass(frozen=True, slots=True)
class ServerConfig:
    """Параметры запуска локального HTTP-сервера."""

    host: str
    port: int
    max_sessions: int
    max_upload_bytes: int


def load_env_file(env_path: Path | None = None) -> dict[str, str]:
    """Читает локальный .env без перезаписи существующих переменных окружения."""
    if env_path is None:
        repo_env = Path(__file__).resolve().parent.parent / ".env"
        cwd_env = Path.cwd() / ".env"
        target = repo_env if repo_env.is_file() else cwd_env
    else:
        target = Path(env_path)

    loaded: dict[str, str] = {}
    if not target.is_file():
        return loaded

    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        loaded[key] = value
        # Системные переменные окружения имеют приоритет над локальным .env
        os.environ.setdefault(key, value)

    return loaded


def _env_int(name: str, default: int) -> int:
    """Читает целочисленную переменную окружения с понятной ошибкой формата."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Переменная окружения {name} должна быть целым числом (получено '{raw}').") from exc


def resolve_config(
    argv: Sequence[str] | None = None,
    *,
    env_path: Path | None = None,
) -> ServerConfig:
    """Собирает итоговую конфигурацию с приоритетом: CLI > env > .env > defaults."""
    load_env_file(env_path)

    env_host = os.environ.get("SMARTZAKUP_HOST", "").strip() or DEFAULT_HOST
    env_port = _env_int("SMARTZAKUP_PORT", DEFAULT_PORT)
    env_max_sessions = _env_int("SMARTZAKUP_MAX_SESSIONS", DEFAULT_MAX_SESSIONS)
    env_max_upload_bytes = _env_int("SMARTZAKUP_MAX_UPLOAD_BYTES", DEFAULT_MAX_UPLOAD_BYTES)

    parser = argparse.ArgumentParser(
        prog="smartzakup",
        description="Локальный веб-сервер аналитического планировщика закупок DraftDuken KZ.",
    )
    parser.add_argument(
        "--host",
        default=env_host,
        help=f"Адрес прослушивания HTTP-сервера (по умолчанию {env_host}).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=env_port,
        help=f"Порт HTTP-сервера (по умолчанию {env_port}).",
    )
    parser.add_argument(
        "--max-sessions",
        type=int,
        default=env_max_sessions,
        help=f"Максимум активных сессий в памяти (по умолчанию {env_max_sessions}).",
    )
    parser.add_argument(
        "--max-upload-bytes",
        type=int,
        default=env_max_upload_bytes,
        help=f"Максимальный размер загружаемого запроса в байтах (по умолчанию {env_max_upload_bytes}).",
    )

    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.port < 0 or args.port > 65535:
        raise ValueError(f"Порт должен находиться в диапазоне 0..65535 (получено {args.port}).")
    if args.max_sessions < 1:
        raise ValueError(f"Лимит --max-sessions должен быть >= 1 (получено {args.max_sessions}).")
    if args.max_upload_bytes < 1024:
        raise ValueError(f"Лимит --max-upload-bytes должен быть >= 1024 байт (получено {args.max_upload_bytes}).")

    return ServerConfig(
        host=args.host,
        port=args.port,
        max_sessions=args.max_sessions,
        max_upload_bytes=args.max_upload_bytes,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Запускает локальный HTTP-сервер DraftDuken KZ."""
    from .server import run_server

    config = resolve_config(argv)
    try:
        run_server(
            config.host,
            config.port,
            max_sessions=config.max_sessions,
            max_upload_bytes=config.max_upload_bytes,
        )
    except KeyboardInterrupt:
        print("\nСервер DraftDuken KZ остановлен.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
