"""Smoke tests for Phase 0 Protocol interfaces and ToolRegistry skeleton."""

from __future__ import annotations

import pytest

from ci_doctor.llm.base import LLMClient, LLMMessage, LLMResponse
from ci_doctor.publish.base import ProposedEdit, PRPublisher, PublishResult
from ci_doctor.rag.base import FailureRecord, Retriever
from ci_doctor.sources.base import LogSource, RunLogs
from ci_doctor.tools.base import Tool, ToolResult
from ci_doctor.tools.registry import ToolRegistry


class _StubLLM:
    def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        max_tokens: int = 2048,
        tools: list[dict[str, object]] | None = None,
    ) -> LLMResponse:
        return LLMResponse(content=f"echo:{len(messages)}", model=model)


class _StubTool:
    @property
    def name(self) -> str:
        return "stub_tool"

    @property
    def description(self) -> str:
        return "A stub tool for interface verification."

    @property
    def input_schema(self) -> dict[str, object]:
        return {"type": "object", "properties": {}}

    def run(self, arguments: dict[str, object]) -> ToolResult:
        return ToolResult(output="ok")


class _StubRetriever:
    def search(self, query: str, *, top_k: int = 3) -> list[FailureRecord]:
        return []


class _StubLogSource:
    def fetch_logs(self, run_id: str) -> RunLogs:
        return RunLogs(run_id=run_id, raw_log="")


class _StubPublisher:
    def publish_diagnosis(
        self,
        *,
        run_id: str,
        body_markdown: str,
        edits: list[ProposedEdit] | None = None,
        dry_run: bool = True,
    ) -> PublishResult:
        return PublishResult(published=False, dry_run=dry_run, target=run_id)


@pytest.mark.unit
def test_protocol_runtime_checks() -> None:
    """Verify stubs satisfy @runtime_checkable protocols.

    Note: @runtime_checkable checks attribute/method presence only;
    full signature compatibility is enforced statically by mypy --strict.
    """
    assert isinstance(_StubLLM(), LLMClient)
    assert isinstance(_StubTool(), Tool)
    assert isinstance(_StubRetriever(), Retriever)
    assert isinstance(_StubLogSource(), LogSource)
    assert isinstance(_StubPublisher(), PRPublisher)


@pytest.mark.unit
def test_tool_registry_register_and_lookup() -> None:
    registry = ToolRegistry()
    tool = _StubTool()
    registry.register(tool)

    assert registry.get("stub_tool") is tool
    assert registry.get("missing") is None
    assert len(registry.list_tools()) == 1
    assert registry.schemas()[0]["name"] == "stub_tool"


@pytest.mark.unit
def test_tool_registry_rejects_duplicate_name() -> None:
    registry = ToolRegistry()
    registry.register(_StubTool())

    with pytest.raises(ValueError, match="already registered"):
        registry.register(_StubTool())
