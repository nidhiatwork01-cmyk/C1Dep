"""Offline integration test confirming DiagnoseAgent works through the MCP server adapter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.config import Settings
from ci_doctor.llm.base import LLMResponse, TokenUsage, ToolCallRequest
from ci_doctor.llm.fake import FakeLLM
from ci_doctor.mcp_server.server import (
    MCPClientTransport,
    MCPServerAdapter,
    build_registry_from_mcp,
)
from ci_doctor.rag.base import FailureRecord
from ci_doctor.rag.store import InMemoryRetriever
from ci_doctor.sources.base import RunLogs
from ci_doctor.tools.get_logs import GetLogsTool
from ci_doctor.tools.read_file import ReadFileTool
from ci_doctor.tools.registry import ToolRegistry
from ci_doctor.tools.search_failures import SearchFailuresTool


class _StubLogSource:
    def fetch_logs(self, run_id: str) -> RunLogs:
        return RunLogs(
            run_id=run_id,
            raw_log="ModuleNotFoundError: No module named 'yaml'\nSee pyproject.toml",
        )


@pytest.mark.integration
def test_agent_diagnoses_through_mcp_server_adapter(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "victim-app"\ndependencies = ["pydantic>=2.7.0"]\n',
        encoding="utf-8",
    )

    retriever = InMemoryRetriever()
    retriever.add(
        [
            FailureRecord(
                case_id="case_01_missing_package",
                category="missing_package",
                summary="ModuleNotFoundError: No module named 'yaml'",
                root_cause="Missing pyyaml in pyproject.toml",
                fix_summary="Add pyyaml>=6.0.1",
            )
        ]
    )

    server_registry = ToolRegistry()
    server_registry.register(GetLogsTool(_StubLogSource()))
    server_registry.register(ReadFileTool(tmp_path))
    server_registry.register(SearchFailuresTool(retriever))

    mcp_server = MCPServerAdapter(server_registry)
    assert isinstance(mcp_server, MCPClientTransport)

    # Agent discovers tools through the MCP transport rather than direct Tool instances
    client_registry = build_registry_from_mcp(mcp_server)
    assert {t.name for t in client_registry.list_tools()} == {
        "get_logs",
        "read_file",
        "search_failures",
    }

    final_json = json.dumps(
        {
            "in_scope": True,
            "category": "missing_package",
            "root_cause": "Missing pyyaml in pyproject.toml.",
            "confidence": 0.97,
            "proposed_edits": [{"file_path": "pyproject.toml", "description": "Add pyyaml>=6.0.1"}],
            "refusal_reason": None,
        }
    )

    llm = FakeLLM(
        [
            LLMResponse(
                content="",
                usage=TokenUsage(90, 20),
                tool_calls=(
                    ToolCallRequest(
                        id="mcp-1",
                        name="search_failures",
                        arguments={"query": "No module named yaml"},
                    ),
                    ToolCallRequest(
                        id="mcp-2",
                        name="read_file",
                        arguments={"path": "pyproject.toml"},
                    ),
                ),
            ),
            LLMResponse(content=final_json, usage=TokenUsage(180, 50)),
        ]
    )

    agent = DiagnoseAgent(
        llm=llm,
        settings=Settings(model="test-model", max_tool_calls=5),
        prompt_name="v2_structured",
        tools=client_registry,
    )
    result = agent.diagnose(
        RunLogs(
            run_id="mcp-int-1",
            raw_log="ModuleNotFoundError: No module named 'yaml'\nSee pyproject.toml",
        )
    )

    assert result.status == "success"
    assert result.cost.tool_calls == 2
    assert result.diagnosis is not None
    assert result.diagnosis.proposed_edits[0].file_path == "pyproject.toml"
    # Confirm tool outputs from MCP actually reached the LLM in the second turn
    tool_messages = [m for m in llm.calls[1].messages if m.role == "tool"]
    assert len(tool_messages) == 2
    assert "case_01_missing_package" in tool_messages[0].content
    assert "victim-app" in tool_messages[1].content
