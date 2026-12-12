"""Offline end-to-end demo of CI Doctor (no API keys required)."""

from __future__ import annotations

import json
from pathlib import Path

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.agent.router import ScopeRouter
from ci_doctor.config import Settings
from ci_doctor.llm.base import LLMResponse, TokenUsage, ToolCallRequest
from ci_doctor.llm.fake import FakeLLM
from ci_doctor.publish.github_pr import GitHubPRPublisher, format_diagnosis_comment
from ci_doctor.rag.ingest import ingest_cases
from ci_doctor.rag.store import InMemoryRetriever
from ci_doctor.sources.base import RunLogs
from ci_doctor.tools.check_python_version import CheckPythonVersionTool
from ci_doctor.tools.read_file import ReadFileTool
from ci_doctor.tools.registry import ToolRegistry
from ci_doctor.tools.search_failures import SearchFailuresTool

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    retriever = InMemoryRetriever()
    ingest_cases(ROOT / "evals" / "cases", retriever)

    registry = ToolRegistry()
    registry.register(ReadFileTool(ROOT / "victim_repo"))
    registry.register(SearchFailuresTool(retriever))
    registry.register(CheckPythonVersionTool(ROOT / "victim_repo"))

    final_diagnosis = {
        "in_scope": True,
        "category": "missing_package",
        "root_cause": "pyyaml is imported in src/victim_app/app.py but missing from pyproject.toml.",
        "confidence": 0.96,
        "proposed_edits": [
            {
                "file_path": "pyproject.toml",
                "description": "Add 'pyyaml>=6.0.1' to project.dependencies.",
                "diff": '+    "pyyaml>=6.0.1",',
            }
        ],
        "refusal_reason": None,
    }
    llm = FakeLLM(
        [
            LLMResponse(
                content="",
                usage=TokenUsage(160, 30),
                tool_calls=(
                    ToolCallRequest(
                        id="demo-1",
                        name="search_failures",
                        arguments={"query": "ModuleNotFoundError: No module named 'yaml'"},
                    ),
                    ToolCallRequest(
                        id="demo-2",
                        name="read_file",
                        arguments={"path": "pyproject.toml"},
                    ),
                ),
            ),
            LLMResponse(content=json.dumps(final_diagnosis), usage=TokenUsage(320, 95)),
        ]
    )

    agent = DiagnoseAgent(
        llm=llm,
        settings=Settings(model="demo-offline-model"),
        prompt_name="v3_specialist",
        tools=registry,
        router=ScopeRouter(),
    )
    sample_log = (ROOT / "evals" / "cases" / "case_01_missing_package" / "log.txt").read_text(
        encoding="utf-8"
    )
    result = agent.diagnose(RunLogs(run_id="demo-001", raw_log=sample_log))

    comment = format_diagnosis_comment(result)
    pub = GitHubPRPublisher(repository="owner/victim-repo", issue_number=1).publish_diagnosis(
        run_id=result.run_id,
        body_markdown=comment,
        dry_run=True,
    )
    print(comment)
    print(f"\n[Publish Status] dry_run={pub.dry_run} published={pub.published} ({pub.message})")


if __name__ == "__main__":
    main()
