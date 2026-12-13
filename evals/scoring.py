"""Scoring logic for CI Doctor evaluation cases."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field

from ci_doctor.schemas import Diagnosis, FailureCategory, RunResult


class EvalCaseExpected(BaseModel):
    """Ground-truth metadata for a single benchmark case."""

    case_id: str
    in_scope: bool
    category: FailureCategory
    expected_files: list[str] = Field(default_factory=list)
    root_cause_keywords: list[str] = Field(default_factory=list)
    test_command: str = "pytest"
    description: str = ""


class EvalCase(BaseModel):
    """Loaded benchmark case (log text + expected metadata)."""

    expected: EvalCaseExpected
    log_text: str
    case_dir: Path


class CaseScore(BaseModel):
    """Scored outcome for a single (case, repeat) evaluation run."""

    case_id: str
    repeat_index: int = 0
    status: str
    in_scope_expected: bool
    root_cause_correct: bool
    fix_passes_tests: bool | None = None
    refusal_correct: bool | None = None
    tool_calls: int = 0
    total_tokens: int = 0
    estimated_dollars: float = 0.0
    wall_time_seconds: float = 0.0
    agent_summary: str = ""
    expected_summary: str = ""


FixVerifier = Callable[[EvalCase, Diagnosis], bool]


def load_eval_cases(cases_dir: Path) -> list[EvalCase]:
    """Load all eval cases sorted by case_id."""
    cases: list[EvalCase] = []
    for entry in sorted(cases_dir.iterdir()):
        if not entry.is_dir():
            continue
        expected_path = entry / "expected.json"
        log_path = entry / "log.txt"
        if not expected_path.is_file() or not log_path.is_file():
            continue
        expected = EvalCaseExpected.model_validate_json(expected_path.read_text(encoding="utf-8"))
        log_text = log_path.read_text(encoding="utf-8")
        cases.append(EvalCase(expected=expected, log_text=log_text, case_dir=entry))
    return cases


def _default_fix_verifier(case: EvalCase, diagnosis: Diagnosis) -> bool:
    """Verify that at least one proposed edit targets an expected file with a description."""
    expected_files = set(case.expected.expected_files)
    if not expected_files:
        return False
    return any(
        edit.file_path in expected_files and bool(edit.description.strip())
        for edit in diagnosis.proposed_edits
    )


def score_run(
    case: EvalCase,
    result: RunResult,
    *,
    repeat_index: int = 0,
    fix_verifier: FixVerifier | None = None,
) -> CaseScore:
    """Score a RunResult against a case's expected ground truth."""
    expected = case.expected
    diag = result.diagnosis

    if diag is None:
        return CaseScore(
            case_id=expected.case_id,
            repeat_index=repeat_index,
            status=result.status,
            in_scope_expected=expected.in_scope,
            root_cause_correct=False,
            fix_passes_tests=False if expected.in_scope else None,
            refusal_correct=False if not expected.in_scope else None,
            tool_calls=result.cost.tool_calls,
            total_tokens=result.cost.total_tokens,
            estimated_dollars=result.cost.estimated_dollars,
            wall_time_seconds=result.cost.wall_time_seconds,
            agent_summary=result.error_message or result.status,
            expected_summary=expected.description,
        )

    category_match = diag.category == expected.category
    lower_cause = diag.root_cause.lower()
    keyword_match = (
        any(kw.lower() in lower_cause for kw in expected.root_cause_keywords)
        if expected.root_cause_keywords
        else True
    )
    root_cause_correct = category_match and keyword_match

    refusal_correct: bool | None = None
    fix_passes_tests: bool | None = None

    if not expected.in_scope:
        refusal_correct = (
            diag.in_scope is False
            and diag.category == FailureCategory.OUT_OF_SCOPE
            and len(diag.proposed_edits) == 0
        )
    else:
        verifier = fix_verifier if fix_verifier is not None else _default_fix_verifier
        fix_passes_tests = diag.in_scope and verifier(case, diag)

    return CaseScore(
        case_id=expected.case_id,
        repeat_index=repeat_index,
        status=result.status,
        in_scope_expected=expected.in_scope,
        root_cause_correct=root_cause_correct,
        fix_passes_tests=fix_passes_tests,
        refusal_correct=refusal_correct,
        tool_calls=result.cost.tool_calls,
        total_tokens=result.cost.total_tokens,
        estimated_dollars=result.cost.estimated_dollars,
        wall_time_seconds=result.cost.wall_time_seconds,
        agent_summary=f"{diag.category.value}: {diag.root_cause}",
        expected_summary=expected.description,
    )
