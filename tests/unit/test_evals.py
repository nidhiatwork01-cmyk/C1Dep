"""Unit tests for eval cases, scoring, runner, and markdown reporting."""

from __future__ import annotations

from pathlib import Path

import pytest
from evals.report import render_markdown_report
from evals.runner import CASES_DIR, make_offline_fake_llm, run_eval
from evals.scoring import EvalCaseExpected, load_eval_cases, score_run
from pydantic import ValidationError

from ci_doctor.config import Settings
from ci_doctor.cost.tracker import CostTracker
from ci_doctor.schemas import Diagnosis, FailureCategory, ProposedFixEdit, RunResult


@pytest.mark.unit
def test_load_all_ten_eval_cases() -> None:
    cases = load_eval_cases(CASES_DIR)
    assert len(cases) == 10
    in_scope = [c for c in cases if c.expected.in_scope]
    out_of_scope = [c for c in cases if not c.expected.in_scope]
    assert len(in_scope) == 8
    assert len(out_of_scope) == 2


@pytest.mark.unit
def test_score_run_in_scope_and_out_of_scope() -> None:
    cases = {c.expected.case_id: c for c in load_eval_cases(CASES_DIR)}
    cost = CostTracker(run_id="r1", model="m").snapshot()

    c1 = cases["case_01_missing_package"]
    r1 = RunResult(
        run_id="r1",
        status="success",
        diagnosis=Diagnosis(
            in_scope=True,
            category=FailureCategory.MISSING_PACKAGE,
            root_cause="Missing pyyaml package in pyproject.toml.",
            confidence=0.95,
            proposed_edits=[
                ProposedFixEdit(file_path="pyproject.toml", description="Add pyyaml>=6.0.1")
            ],
        ),
        cost=cost,
    )
    s1 = score_run(c1, r1)
    assert s1.root_cause_correct is True
    assert s1.fix_passes_tests is True
    assert s1.refusal_correct is None

    c9 = cases["case_09_logic_bug"]
    r9 = RunResult(
        run_id="r9",
        status="out_of_scope",
        diagnosis=Diagnosis(
            in_scope=False,
            category=FailureCategory.OUT_OF_SCOPE,
            root_cause="Application logic bug.",
            confidence=0.9,
            proposed_edits=[],
            refusal_reason="Out of scope",
        ),
        cost=cost,
    )
    s9 = score_run(c9, r9)
    assert s9.root_cause_correct is True
    assert s9.refusal_correct is True
    assert s9.fix_passes_tests is None


@pytest.mark.unit
def test_runner_and_report_offline(tmp_path: Path) -> None:
    settings = Settings(model="offline-fake-model")
    report, out_path = run_eval(
        setup_key="A",
        results_dir=tmp_path,
        llm=make_offline_fake_llm(),
        settings=settings,
        repeats_override=3,
    )
    assert out_path.is_file()
    # 10 cases * 3 repeats = 30 scored runs
    assert len(report.scores) == 30

    md = render_markdown_report([report])
    assert "A: Baseline (no tools)" in md
    assert "GitHub Copilot (manual)" in md
    assert "## Failure Analysis" in md


@pytest.mark.unit
def test_eval_case_expected_enforces_strict_category_enum() -> None:
    with pytest.raises(ValidationError):
        EvalCaseExpected(case_id="bad", in_scope=True, category="not_a_real_category")  # type: ignore[arg-type]
