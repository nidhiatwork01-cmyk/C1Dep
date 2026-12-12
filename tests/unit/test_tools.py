"""Unit tests for get_logs, read_file, and search_failures tools."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ci_doctor.rag.base import FailureRecord
from ci_doctor.rag.store import InMemoryRetriever
from ci_doctor.sources.base import RunLogs
from ci_doctor.tools.base import Tool
from ci_doctor.tools.get_logs import GetLogsTool
from ci_doctor.tools.read_file import ReadFileTool
from ci_doctor.tools.search_failures import SearchFailuresTool


class _StubLogSource:
    def fetch_logs(self, run_id: str) -> RunLogs:
        return RunLogs(
            run_id=run_id,
            raw_log="GITHUB_TOKEN=ghp_1234567890abcdefghijklmnop\nError in pyproject.toml",
        )


@pytest.mark.unit
def test_get_logs_tool_redacts_and_frames() -> None:
    tool = GetLogsTool(_StubLogSource())
    assert isinstance(tool, Tool)

    res = tool.run({"run_id": "run-42"})
    assert res.is_error is False
    assert "ghp_1234567890" not in res.output
    assert "<untrusted_ci_log>" in res.output

    bad = tool.run({})
    assert bad.is_error is True


@pytest.mark.unit
def test_read_file_tool_reads_safe_paths_and_blocks_traversal(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
    tool = ReadFileTool(tmp_path, max_bytes=1024)
    assert isinstance(tool, Tool)

    ok = tool.run({"path": "pyproject.toml"})
    assert ok.is_error is False
    assert 'name = "demo"' in ok.output

    traversal = tool.run({"path": "../../etc/passwd"})
    assert traversal.is_error is True
    assert "traversal" in traversal.output.lower()

    missing = tool.run({"path": "does_not_exist.py"})
    assert missing.is_error is True


@pytest.mark.unit
def test_search_failures_tool_returns_ranked_json() -> None:
    store = InMemoryRetriever()
    store.add(
        [
            FailureRecord(
                case_id="case_01",
                category="missing_package",
                summary="ModuleNotFoundError: No module named 'yaml'",
                root_cause="Missing pyyaml",
                fix_summary="Add pyyaml to pyproject.toml",
            )
        ]
    )
    tool = SearchFailuresTool(store)
    assert isinstance(tool, Tool)

    res = tool.run({"query": "No module named yaml", "top_k": 1})
    assert res.is_error is False
    data = json.loads(res.output)
    assert len(data) == 1
    assert data[0]["case_id"] == "case_01"
