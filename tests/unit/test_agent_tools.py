"""Unit tests for DiagnoseAgent tool-use loop and tool-call budget enforcement."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.config import Settings
from ci_doctor.llm.base import LLMResponse, TokenUsage, ToolCallRequest
from ci_doctor.llm.fake import FakeLLM
from ci_doctor.rag.base import FailureRecord
from ci_doctor.rag.store import InMemoryRetriever
from ci_doctor.sources.base import RunLogs
from ci_doctor.tools.read_file import ReadFileTool
from ci_doctor.tools.registry import ToolRegistry
from ci_doctor.tools.search_failures import SearchFailuresTool


def _build_registry(repo_root: Path) -> ToolRegistry:
    retriever = InMemoryRetriever()
    retriever.add(
        [
            FailureRecord(
                case_id="case_01_missing_package",
                category="missing_package",
                summary="No module named 'yaml'",
                root_cause="Missing pyyaml in pyproject.toml",
                fix_summary="Add pyyaml>=6.0.1",
            )
        ]
    )
    registry = ToolRegistry()
    registry.register(ReadFileTool(repo_root))
    registry.register(SearchFailuresTool(retriever))
    return registry


@pytest.mark.unit
def test_agent_executes_tools_and_produces_diagnosis(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["pydantic>=2.7.0"]\n',
        encoding="utf-8",
    )
    registry = _build_registry(tmp_path)

    final_json = json.dumps(
        {
            "in_scope": True,
            "category": "missing_package",
            "root_cause": "pyyaml is missing from pyproject.toml.",
            "confidence": 0.96,
            "proposed_edits": [{"file_path": "pyproject.toml", "description": "Add pyyaml>=6.0.1"}],
            "refusal_reason": None,
        }
    )

    llm = FakeLLM(
        [
            LLMResponse(
                content="",
                usage=TokenUsage(100, 25),
                tool_calls=(
                    ToolCallRequest(
                        id="c1",
                        name="search_failures",
                        arguments={"query": "No module named yaml"},
                    ),
                    ToolCallRequest(
                        id="c2",
                        name="read_file",
                        arguments={"path": "pyproject.toml"},
                    ),
                ),
            ),
            LLMResponse(content=final_json, usage=TokenUsage(220, 60)),
        ]
    )

    agent = DiagnoseAgent(
        llm=llm,
        settings=Settings(model="test-model", max_tool_calls=5),
        prompt_name="v2_structured",
        tools=registry,
    )
    result = agent.diagnose(
        RunLogs(
            run_id="tool-run-1",
            raw_log="ModuleNotFoundError: No module named 'yaml'\nInstalling from pyproject.toml",
        )
    )

    assert result.status == "success"
    assert result.cost.tool_calls == 2
    assert result.cost.input_tokens == 320
    assert result.cost.output_tokens == 85
    assert result.diagnosis is not None
    assert result.diagnosis.proposed_edits[0].file_path == "pyproject.toml"
    assert llm.calls[0].tools is not None
    assert len(llm.calls[0].tools) == 2


@pytest.mark.unit
def test_agent_stops_when_max_tool_calls_reached(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("name = 'demo'\n", encoding="utf-8")
    registry = _build_registry(tmp_path)

    llm = FakeLLM(
        [
            LLMResponse(
                content="",
                usage=TokenUsage(50, 15),
                tool_calls=(
                    ToolCallRequest(
                        id="c1", name="read_file", arguments={"path": "pyproject.toml"}
                    ),
                    ToolCallRequest(
                        id="c2", name="read_file", arguments={"path": "pyproject.toml"}
                    ),
                ),
            ),
        ]
    )
    agent = DiagnoseAgent(
        llm=llm,
        settings=Settings(model="test-model", max_tool_calls=1),
        prompt_name="v2_structured",
        tools=registry,
    )
    result = agent.diagnose(RunLogs(run_id="tool-cap-1", raw_log="Error in pyproject.toml"))

    assert result.status == "budget_exceeded"
    assert result.partial is True
    assert result.cost.tool_calls == 1
    assert "max_tool_calls" in (result.error_message or "")
