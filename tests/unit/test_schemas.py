"""Unit tests for Pydantic schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from ci_doctor.schemas import (
    CostRecord,
    Diagnosis,
    FailureCategory,
    ProposedFixEdit,
    RunResult,
)


@pytest.mark.unit
def test_valid_in_scope_diagnosis() -> None:
    diag = Diagnosis(
        in_scope=True,
        category=FailureCategory.MISSING_PACKAGE,
        root_cause="Missing 'httpx' dependency in pyproject.toml.",
        confidence=0.95,
        proposed_edits=[
            ProposedFixEdit(
                file_path="pyproject.toml",
                description="Add httpx>=0.27.0 to dependencies.",
            )
        ],
    )
    assert diag.in_scope is True
    assert diag.category == FailureCategory.MISSING_PACKAGE


@pytest.mark.unit
def test_valid_out_of_scope_diagnosis() -> None:
    diag = Diagnosis(
        in_scope=False,
        category=FailureCategory.OUT_OF_SCOPE,
        root_cause="AssertionError in business logic.",
        confidence=0.9,
        proposed_edits=[],
        refusal_reason="Application logic bug is out of scope for CI Doctor.",
    )
    assert diag.in_scope is False
    assert diag.refusal_reason is not None


@pytest.mark.unit
def test_out_of_scope_requires_refusal_and_no_edits() -> None:
    with pytest.raises(ValidationError, match="refusal_reason"):
        Diagnosis(
            in_scope=False,
            category=FailureCategory.OUT_OF_SCOPE,
            root_cause="Flaky test",
            confidence=0.8,
        )

    with pytest.raises(ValidationError, match="must not propose file edits"):
        Diagnosis(
            in_scope=False,
            category=FailureCategory.OUT_OF_SCOPE,
            root_cause="Flaky test",
            confidence=0.8,
            proposed_edits=[ProposedFixEdit(file_path="tests/test_a.py", description="x")],
            refusal_reason="Out of scope",
        )


@pytest.mark.unit
def test_in_scope_cannot_use_out_of_scope_category() -> None:
    with pytest.raises(ValidationError, match="cannot use category='out_of_scope'"):
        Diagnosis(
            in_scope=True,
            category=FailureCategory.OUT_OF_SCOPE,
            root_cause="Something",
            confidence=0.5,
        )


@pytest.mark.unit
def test_cost_record_and_run_result() -> None:
    cost = CostRecord(
        run_id="run-123",
        model="test-model",
        input_tokens=100,
        output_tokens=50,
        tool_calls=2,
        wall_time_seconds=0.42,
        estimated_dollars=0.001,
    )
    assert cost.total_tokens == 150
    result = RunResult(run_id="run-123", status="success", cost=cost)
    assert result.partial is False
