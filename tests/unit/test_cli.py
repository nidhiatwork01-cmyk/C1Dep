"""Unit tests for the Typer CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ci_doctor.cli import app, run_diagnosis
from ci_doctor.config import Settings
from ci_doctor.llm.base import LLMResponse, TokenUsage
from ci_doctor.llm.fake import FakeLLM


@pytest.mark.unit
def test_run_diagnosis_helper_with_fake_llm(tmp_path: Path) -> None:
    log_file = tmp_path / "log.txt"
    log_file.write_text("ModuleNotFoundError: No module named 'pydantic'", encoding="utf-8")

    payload = json.dumps(
        {
            "in_scope": True,
            "category": "missing_package",
            "root_cause": "pydantic is not installed.",
            "confidence": 0.9,
            "proposed_edits": [],
            "refusal_reason": None,
        }
    )
    llm = FakeLLM([LLMResponse(content=payload, usage=TokenUsage(40, 20))])
    settings = Settings(model="test-model")

    code, output = run_diagnosis(
        log_file=log_file,
        run_id="cli-run-1",
        prompt_name="v1_baseline",
        settings=settings,
        llm=llm,
    )

    assert code == 0
    parsed = json.loads(output)
    assert parsed["run_id"] == "cli-run-1"
    assert parsed["status"] == "success"
    assert parsed["cost"]["input_tokens"] == 40


@pytest.mark.unit
def test_cli_fails_cleanly_without_model_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_file = tmp_path / "log.txt"
    log_file.write_text("some error", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CIDOCTOR_MODEL", raising=False)

    runner = CliRunner()
    result = runner.invoke(app, ["diagnose", "--log-file", str(log_file)])

    assert result.exit_code == 2
    assert "CIDOCTOR_MODEL" in result.stdout
