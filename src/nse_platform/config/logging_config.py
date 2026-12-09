"""Structured logging configuration with run-context correlation and secret scrubbing."""

from __future__ import annotations

import contextvars
import json
import logging
import re
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

_RUN_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("run_id", default="-")
_SOURCE_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("source_name", default="-")
_DATASET_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("dataset_type", default="-")

_DSN_PASSWORD_RE = re.compile(r"(postgresql(?:\+\w+)?://[^:\s/]+:)([^@\s]+)(@)")


def set_run_context(
    *,
    run_id: str | None = None,
    source_name: str | None = None,
    dataset_type: str | None = None,
) -> None:
    """Bind correlation identifiers to the current execution context."""
    if run_id is not None:
        _RUN_ID_CTX.set(run_id)
    if source_name is not None:
        _SOURCE_CTX.set(source_name)
    if dataset_type is not None:
        _DATASET_CTX.set(dataset_type)


def clear_run_context() -> None:
    """Reset correlation identifiers to their defaults."""
    _RUN_ID_CTX.set("-")
    _SOURCE_CTX.set("-")
    _DATASET_CTX.set("-")


def scrub_sensitive_text(text: str) -> str:
    """Mask database passwords if a DSN string appears in a log message."""
    return _DSN_PASSWORD_RE.sub(r"\1***\3", text)


class RunContextFilter(logging.Filter):
    """Inject run correlation fields and scrub credential patterns from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = _RUN_ID_CTX.get()
        record.source_name = _SOURCE_CTX.get()
        record.dataset_type = _DATASET_CTX.get()
        if isinstance(record.msg, str):
            record.msg = scrub_sensitive_text(record.msg)
        return True


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line JSON for machine-readable log files."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp_utc": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "run_id": getattr(record, "run_id", "-"),
            "source_name": getattr(record, "source_name", "-"),
            "dataset_type": getattr(record, "dataset_type", "-"),
            "message": scrub_sensitive_text(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = scrub_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=True)


class ConsoleLogFormatter(logging.Formatter):
    """Readable structured console formatter including run correlation metadata."""

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        run_id = getattr(record, "run_id", "-")
        source = getattr(record, "source_name", "-")
        dataset = getattr(record, "dataset_type", "-")
        msg = scrub_sensitive_text(record.getMessage())
        line = (
            f"{ts} | {record.levelname:<8} | {record.name} | "
            f"run={run_id} source={source} dataset={dataset} | {msg}"
        )
        if record.exc_info:
            line = f"{line}\n{scrub_sensitive_text(self.formatException(record.exc_info))}"
        return line


def configure_logging(
    *,
    level: str = "INFO",
    log_format: str = "console",
    log_file_path: Path | None = None,
) -> logging.Logger:
    """Configure the root ``nse_platform`` logger with console and optional rotating file output."""
    logger = logging.getLogger("nse_platform")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    context_filter = RunContextFilter()

    console_handler = logging.StreamHandler()
    console_handler.addFilter(context_filter)
    console_handler.setFormatter(
        JsonLogFormatter() if log_format == "json" else ConsoleLogFormatter()
    )
    logger.addHandler(console_handler)

    if log_file_path is not None:
        log_file_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            filename=log_file_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.addFilter(context_filter)
        file_handler.setFormatter(JsonLogFormatter())
        logger.addHandler(file_handler)

    return logger
