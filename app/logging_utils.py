from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Any, Generator
from uuid import uuid4

from app.config import get_settings

_LOGGER_NAMES = {
    "app": "servicos.app",
    "audit": "servicos.audit",
    "security": "servicos.security",
    "jobs": "servicos.jobs",
}

_FILE_FIELDS = {
    "app": "app_file",
    "audit": "audit_file",
    "security": "security_file",
    "jobs": "jobs_file",
}

_LOG_CONTEXT: ContextVar[dict[str, Any] | None] = ContextVar("servicos_log_context", default=None)
_LOGGING_READY = False


class JsonLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds").replace(
                "+00:00",
                "Z",
            ),
            "level": record.levelname,
            "event": getattr(record, "event_name", record.name),
            "message": record.getMessage(),
        }

        extra_fields = getattr(record, "extra_fields", {})
        if isinstance(extra_fields, dict):
            for key, value in extra_fields.items():
                if value is None:
                    continue
                payload[key] = value

        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging() -> None:
    global _LOGGING_READY
    if _LOGGING_READY:
        return

    settings = get_settings()
    logging_directory = settings.logging.directory_path
    logging_directory.mkdir(parents=True, exist_ok=True)

    log_level = _resolve_log_level(settings.logging.level)
    rotation_max_bytes = max(1, settings.logging.rotation_max_bytes)
    rotation_backup_count = max(1, settings.logging.rotation_backup_count)

    for category, logger_name in _LOGGER_NAMES.items():
        logger = logging.getLogger(logger_name)
        logger.setLevel(log_level)
        logger.propagate = False

        log_path = logging_directory / getattr(settings.logging, _FILE_FIELDS[category])
        handler = RotatingFileHandler(
            log_path,
            maxBytes=rotation_max_bytes,
            backupCount=rotation_backup_count,
            encoding="utf-8",
        )
        handler.setLevel(log_level)
        handler.setFormatter(JsonLineFormatter())

        logger.handlers.clear()
        logger.addHandler(handler)

    _LOGGING_READY = True


def generate_request_id(prefix: str = "req") -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


@contextmanager
def bind_log_context(**values: Any) -> Generator[None, None, None]:
    current_context = get_log_context()
    merged_context = current_context.copy()
    merged_context.update({key: value for key, value in values.items() if value is not None})
    token = _LOG_CONTEXT.set(merged_context)
    try:
        yield
    finally:
        _LOG_CONTEXT.reset(token)


def get_log_context() -> dict[str, Any]:
    return (_LOG_CONTEXT.get() or {}).copy()


def truncate_for_log(value: str | None, limit: int | None = None) -> str:
    if value is None:
        return ""

    text = value.strip()
    if not text:
        return ""

    preview_limit = limit or get_settings().logging.command_preview_chars
    if len(text) <= preview_limit:
        return text

    return f"{text[:preview_limit]}...(truncated)"


def log_app_event(event: str, message: str, level: int = logging.INFO, **fields: Any) -> None:
    _log_event("app", event, message, level=level, **fields)


def log_audit_event(event: str, message: str, level: int = logging.INFO, **fields: Any) -> None:
    _log_event("audit", event, message, level=level, **fields)


def log_security_event(event: str, message: str, level: int = logging.WARNING, **fields: Any) -> None:
    _log_event("security", event, message, level=level, **fields)


def log_job_event(event: str, message: str, level: int = logging.INFO, **fields: Any) -> None:
    _log_event("jobs", event, message, level=level, **fields)


def _log_event(category: str, event: str, message: str, level: int, **fields: Any) -> None:
    setup_logging()
    logger = logging.getLogger(_LOGGER_NAMES[category])
    extra_fields = get_log_context()
    extra_fields.update({key: value for key, value in fields.items() if value is not None})
    logger.log(level, message, extra={"event_name": event, "extra_fields": extra_fields})


def _resolve_log_level(level_name: str) -> int:
    resolved_level = getattr(logging, level_name.upper(), None)
    if isinstance(resolved_level, int):
        return resolved_level
    return logging.INFO
