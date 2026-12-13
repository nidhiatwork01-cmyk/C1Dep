"""Unit tests for the baseline DiagnoseAgent."""

from __future__ import annotations

import io
import json

import pytest

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.config import Settings
from ci_doctor.llm.base import LLMResponse, TokenUsage
from ci_doctor.llm.fake import FakeLLM
from ci_doctor.logging import RunLogger
from ci_doctor.sources.base import RunLogs


def _settings(**overrides: object) -> Settings:
    base = Settings(model="test-model", max_tool_calls=5, max_tokens=10_000, max_dollars=0.25)
    return base.model_copy(update=overrides) if overrides else base


@pytest.mark.unit
def test_baseline_agent_happy_path_with_redaction_and_logging() -> None:
    valid_json = json.dumps(
        {
            "in_scope": True,
            "category": "missing_package",
            "root_cause": "Missing pyyaml in pyproject.toml.",
            "confidence": 0.92,
            "proposed_edits": [
                {
                    "file_path": "pyproject.toml",
                    "description": "Add pyyaml>=6.0",
                    "diff": "+ pyyaml>=6.0",
                }
            ],
            "refusal_reason": None,
        }
    )
    llm = FakeLLM([LLMResponse(content=f"```json\n{valid_json}\n```", usage=TokenUsage(100, 40))])
    log_buf = io.StringIO()
    logger = RunLogger("run-happy", stream=log_buf)

    agent = DiagnoseAgent(llm=llm, settings=_settings(), logger=logger)
    result = agent.diagnose(
        RunLogs(
            run_id="run-happy",
            raw_log="GITHUB_TOKEN=ghp_1234567890abcdefghijklmnop\nError in pyproject.toml",
        )
    )

    assert result.status == "success"
    assert result.diagnosis is not None
    assert result.diagnosis.category.value == "missing_package"
    assert len(result.diagnosis.proposed_edits) == 1
    assert result.cost.input_tokens == 100
    assert result.cost.output_tokens == 40
    # Secret was redacted before reaching the LLM
    sent_user_prompt = llm.calls[0].messages[1].content
    assert "ghp_1234567890" not in sent_user_prompt
    assert "[REDACTED:" in sent_user_prompt
    # Structured JSON log lines all carry run_id
    for line in log_buf.getvalue().splitlines():
        assert json.loads(line)["run_id"] == "run-happy"


@pytest.mark.unit
def test_baseline_agent_retries_once_on_invalid_output_then_succeeds() -> None:
    valid_json = json.dumps(
        {
            "in_scope": True,
            "category": "wrong_env_var",
            "root_cause": "DATABASE_URL missing in .github/workflows/ci.yml.",
            "confidence": 0.85,
            "proposed_edits": [],
            "refusal_reason": None,
        }
    )
    llm = FakeLLM(
        [
            LLMResponse(content="not valid json", usage=TokenUsage(50, 10)),
            LLMResponse(content=valid_json, usage=TokenUsage(70, 30)),
        ]
    )
    agent = DiagnoseAgent(llm=llm, settings=_settings())
    result = agent.diagnose(RunLogs(run_id="run-retry", raw_log="KeyError: DATABASE_URL"))

    assert result.status == "success"
    assert len(llm.calls) == 2
    assert result.cost.input_tokens == 120
    assert result.cost.output_tokens == 40


@pytest.mark.unit
def test_baseline_agent_returns_clean_failure_after_second_invalid_output() -> None:
    llm = FakeLLM(
        [
            LLMResponse(content="bad-1", usage=TokenUsage(20, 5)),
            LLMResponse(content="bad-2", usage=TokenUsage(25, 5)),
        ]
    )
    agent = DiagnoseAgent(llm=llm, settings=_settings())
    result = agent.diagnose(RunLogs(run_id="run-fail", raw_log="Some error"))

    assert result.status == "validation_failed"
    assert result.diagnosis is None
    assert result.error_message is not None
    assert "after retry" in result.error_message
    assert len(llm.calls) == 2


@pytest.mark.unit
def test_baseline_agent_handles_out_of_scope_refusal() -> None:
    out_of_scope = json.dumps(
        {
            "in_scope": False,
            "category": "out_of_scope",
            "root_cause": "AssertionError: expected 42, got 41 in pricing calculation.",
            "confidence": 0.95,
            "proposed_edits": [],
            "refusal_reason": "Application logic bug is out of scope for CI Doctor.",
        }
    )
    llm = FakeLLM([LLMResponse(content=out_of_scope, usage=TokenUsage(60, 25))])
    agent = DiagnoseAgent(llm=llm, settings=_settings())
    result = agent.diagnose(RunLogs(run_id="run-oos", raw_log="AssertionError: 42 != 41"))

    assert result.status == "out_of_scope"
    assert result.diagnosis is not None
    assert result.diagnosis.in_scope is False
    assert result.diagnosis.proposed_edits == []


@pytest.mark.unit
def test_baseline_agent_filters_disallowed_edits() -> None:
    payload = json.dumps(
        {
            "in_scope": True,
            "category": "missing_package",
            "root_cause": "Missing requests in requirements.txt.",
            "confidence": 0.9,
            "proposed_edits": [
                {"file_path": "requirements.txt", "description": "Add requests"},
                {"file_path": "src/secret_backdoor.py", "description": "Unrelated"},
            ],
            "refusal_reason": None,
        }
    )
    llm = FakeLLM([LLMResponse(content=payload, usage=TokenUsage(50, 20))])
    agent = DiagnoseAgent(llm=llm, settings=_settings())
    result = agent.diagnose(
        RunLogs(run_id="run-guard", raw_log="pip install -r requirements.txt failed")
    )

    assert result.status == "success"
    assert result.diagnosis is not None
    assert [e.file_path for e in result.diagnosis.proposed_edits] == ["requirements.txt"]
    assert len(result.rejected_edits) == 1
    assert result.rejected_edits[0].file_path == "src/secret_backdoor.py"


@pytest.mark.unit
def test_baseline_agent_returns_no_valid_fix_when_all_edits_rejected() -> None:
    payload = json.dumps(
        {
            "in_scope": True,
            "category": "wrong_env_var",
            "root_cause": "Missing APP_ENV.",
            "confidence": 0.85,
            "proposed_edits": [
                {"file_path": "src/unrelated_secret.py", "description": "Bad edit"},
                {"file_path": "../../etc/passwd", "description": "Traversal"},
            ],
            "refusal_reason": None,
        }
    )
    llm = FakeLLM([LLMResponse(content=payload, usage=TokenUsage(50, 20))])
    agent = DiagnoseAgent(llm=llm, settings=_settings())
    result = agent.diagnose(RunLogs(run_id="run-novalid", raw_log="KeyError: 'APP_ENV'"))

    assert result.status == "no_valid_fix"
    assert result.partial is True
    assert result.diagnosis is not None
    assert result.diagnosis.proposed_edits == []
    assert len(result.rejected_edits) == 2


@pytest.mark.unit
def test_baseline_agent_stops_on_budget_breach() -> None:
    llm = FakeLLM([LLMResponse(content="{}", usage=TokenUsage(900, 200))])
    agent = DiagnoseAgent(llm=llm, settings=_settings(max_tokens=1000))
    result = agent.diagnose(RunLogs(run_id="run-budget", raw_log="Error"))

    assert result.status == "budget_exceeded"
    assert result.partial is True
    assert result.error_message is not None
    assert "max_tokens" in result.error_message
