"""Unit tests for ScopeRouter and agent router integration."""

from __future__ import annotations

import pytest

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.agent.router import ScopeRouter
from ci_doctor.config import Settings
from ci_doctor.llm.fake import FakeLLM
from ci_doctor.schemas import FailureCategory
from ci_doctor.sources.base import RunLogs


@pytest.mark.unit
def test_scope_router_classifies_in_niche_and_out_of_scope() -> None:
    router = ScopeRouter()

    in_niche = router.classify("ModuleNotFoundError: No module named 'yaml'")
    assert in_niche.in_scope is True
    assert in_niche.suggested_category == FailureCategory.MISSING_PACKAGE

    flaky = router.classify(
        "FAILED tests/test_timing.py::test_cache_timing - assert 0.0142 < 0.01\n"
        "Note: Passed on previous run"
    )
    assert flaky.in_scope is False
    assert flaky.suggested_category == FailureCategory.OUT_OF_SCOPE

    logic = router.classify(
        "FAILED tests/test_app.py::test_calculate_discount - assert 120.0 == 80.0"
    )
    assert logic.in_scope is False


@pytest.mark.unit
def test_agent_with_router_refuses_out_of_scope_without_calling_llm() -> None:
    # FakeLLM with zero responses proves the router short-circuits before any LLM call.
    llm = FakeLLM(responses=[])
    agent = DiagnoseAgent(
        llm=llm,
        settings=Settings(model="test-model"),
        prompt_name="v3_specialist",
        router=ScopeRouter(),
    )

    result = agent.diagnose(
        RunLogs(
            run_id="router-oos-1",
            raw_log="FAILED tests/test_app.py::test_calculate_discount - assert 120.0 == 80.0",
        )
    )

    assert result.status == "out_of_scope"
    assert result.diagnosis is not None
    assert result.diagnosis.in_scope is False
    assert result.diagnosis.proposed_edits == []
    assert result.cost.total_tokens == 0
    assert len(llm.calls) == 0
