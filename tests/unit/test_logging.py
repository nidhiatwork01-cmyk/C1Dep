"""Unit tests for structured JSON logging with run_id."""

from __future__ import annotations

import io
import json

import pytest

from ci_doctor.logging import RunLogger


@pytest.mark.unit
def test_run_logger_emits_valid_json_with_run_id() -> None:
    buf = io.StringIO()
    logger = RunLogger("run-abc-123", stream=buf)

    logger.info("Starting diagnosis", event="run_start", setup="A")
    logger.warning("Retrying invalid JSON", event="retry", attempt=1)

    lines = [line for line in buf.getvalue().splitlines() if line.strip()]
    assert len(lines) == 2

    first = json.loads(lines[0])
    assert first["run_id"] == "run-abc-123"
    assert first["level"] == "INFO"
    assert first["event"] == "run_start"
    assert first["data"] == {"setup": "A"}
    assert "timestamp" in first

    second = json.loads(lines[1])
    assert second["run_id"] == "run-abc-123"
    assert second["level"] == "WARNING"
    assert second["data"] == {"attempt": 1}
