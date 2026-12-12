"""Structured JSON logging with a run_id on every log line."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import TextIO

_RESERVED_EXTRA_KEYS = frozenset({"run_id", "event", "data"})


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line JSON objects containing run_id."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "run_id": getattr(record, "run_id", "unknown"),
            "message": record.getMessage(),
        }
        event = getattr(record, "event", None)
        if event is not None:
            payload["event"] = event
        data = getattr(record, "data", None)
        if isinstance(data, dict) and data:
            payload["data"] = data
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class RunLogger:
    """Lightweight structured logger bound to a specific run_id."""

    def __init__(
        self,
        run_id: str,
        *,
        name: str = "ci_doctor",
        level: int = logging.INFO,
        stream: TextIO | None = None,
    ) -> None:
        self.run_id = run_id
        self._logger = logging.getLogger(f"{name}.{run_id}")
        self._logger.setLevel(level)
        self._logger.propagate = False
        self._logger.handlers.clear()

        handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
        handler.setFormatter(JsonLogFormatter())
        self._logger.addHandler(handler)

    def log(
        self,
        level: int,
        message: str,
        *,
        event: str | None = None,
        **data: object,
    ) -> None:
        """Emit a structured JSON log line with run_id."""
        extra: dict[str, object] = {"run_id": self.run_id}
        if event is not None:
            extra["event"] = event
        if data:
            extra["data"] = data
        self._logger.log(level, message, extra=extra)

    def info(self, message: str, *, event: str | None = None, **data: object) -> None:
        """Emit an INFO log line."""
        self.log(logging.INFO, message, event=event, **data)

    def warning(self, message: str, *, event: str | None = None, **data: object) -> None:
        """Emit a WARNING log line."""
        self.log(logging.WARNING, message, event=event, **data)

    def error(self, message: str, *, event: str | None = None, **data: object) -> None:
        """Emit an ERROR log line."""
        self.log(logging.ERROR, message, event=event, **data)
