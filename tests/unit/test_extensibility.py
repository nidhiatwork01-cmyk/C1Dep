"""Extensibility tests: new Tool and new LLMClient work with DiagnoseAgent unchanged."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.config import Settings
from ci_doctor.llm.base import LLMClient
from ci_doctor.llm.openai_stub import OpenAIStubClient
from ci_doctor.sources.base import RunLogs
from ci_doctor.tools.base import Tool
from ci_doctor.tools.check_python_version import CheckPythonVersionTool
from ci_doctor.tools.registry import ToolRegistry


@pytest.mark.unit
def test_new_tool_and_llm_stub_plug_into_agent_without_core_changes(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nrequires-python = ">=3.12"\n',
        encoding="utf-8",
    )
    tool = CheckPythonVersionTool(tmp_path)
    assert isinstance(tool, Tool)
    assert tool.run({}).output == "requires-python = '>=3.12'"

    canned = json.dumps(
        {
            "in_scope": True,
            "category": "bad_python_version",
            "root_cause": "Workflow uses 3.9 but pyproject.toml requires >=3.12.",
            "confidence": 0.94,
            "proposed_edits": [
                {
                    "file_path": ".github/workflows/ci.yml",
                    "description": "Update python-version to '3.12'",
                }
            ],
            "refusal_reason": None,
        }
    )
    llm = OpenAIStubClient(canned_content=canned)
    assert isinstance(llm, LLMClient)

    registry = ToolRegistry()
    registry.register(tool)

    agent = DiagnoseAgent(llm=llm, settings=Settings(model="gpt-stub"), tools=registry)
    result = agent.diagnose(
        RunLogs(
            run_id="ext-1",
            raw_log="ERROR: requires-python >=3.12 in .github/workflows/ci.yml",
        )
    )

    assert result.status == "success"
    assert result.cost.model == "gpt-stub"
    assert result.diagnosis is not None
    assert result.diagnosis.proposed_edits[0].file_path == ".github/workflows/ci.yml"
