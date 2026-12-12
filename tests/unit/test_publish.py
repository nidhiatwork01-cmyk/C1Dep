"""Unit tests for GitHubPRPublisher and comment formatting."""

from __future__ import annotations

from typing import Any

import pytest

from ci_doctor.cost.tracker import CostTracker
from ci_doctor.publish.base import PRPublisher
from ci_doctor.publish.github_pr import GitHubPRPublisher, format_diagnosis_comment
from ci_doctor.schemas import Diagnosis, FailureCategory, ProposedFixEdit, RejectedEdit, RunResult


class _FakeHTTPResponse:
    def raise_for_status(self) -> None:
        return None


class _FakeHTTPClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def post(self, url: str, *, headers: dict[str, str], json: dict[str, str]) -> _FakeHTTPResponse:
        self.calls.append({"url": url, "headers": headers, "json": json})
        return _FakeHTTPResponse()


@pytest.mark.unit
def test_github_publisher_dry_run_makes_no_http_calls() -> None:
    http = _FakeHTTPClient()
    publisher = GitHubPRPublisher(
        repository="owner/repo",
        issue_number=42,
        token="ghp_test",
        http_client=http,
    )
    assert isinstance(publisher, PRPublisher)

    res = publisher.publish_diagnosis(run_id="r1", body_markdown="hello", dry_run=True)
    assert res.published is False
    assert res.dry_run is True
    assert res.target == "owner/repo#42"
    assert http.calls == []


@pytest.mark.unit
def test_github_publisher_posts_comment_when_publish_enabled() -> None:
    http = _FakeHTTPClient()
    publisher = GitHubPRPublisher(
        repository="owner/repo",
        issue_number=7,
        token="ghp_secret",
        http_client=http,
    )

    res = publisher.publish_diagnosis(run_id="r2", body_markdown="## Diagnosis", dry_run=False)
    assert res.published is True
    assert res.dry_run is False
    assert len(http.calls) == 1
    assert http.calls[0]["url"] == "https://api.github.com/repos/owner/repo/issues/7/comments"
    assert http.calls[0]["json"] == {"body": "## Diagnosis"}


@pytest.mark.unit
def test_format_diagnosis_comment_includes_root_cause_edits_and_cost() -> None:
    cost = CostTracker(run_id="r3", model="m").snapshot()
    run_result = RunResult(
        run_id="r3",
        status="success",
        diagnosis=Diagnosis(
            in_scope=True,
            category=FailureCategory.MISSING_PACKAGE,
            root_cause="pyyaml is missing.",
            confidence=0.95,
            proposed_edits=[
                ProposedFixEdit(file_path="pyproject.toml", description="Add pyyaml>=6.0.1")
            ],
        ),
        rejected_edits=[RejectedEdit(file_path=".env", reason="Not in log or allowlist")],
        cost=cost,
    )
    md = format_diagnosis_comment(run_result)
    assert "## CI Doctor Diagnosis" in md
    assert "pyyaml is missing." in md
    assert "`pyproject.toml`" in md
    assert "Rejected Edits" in md
    assert "Cost:" in md
