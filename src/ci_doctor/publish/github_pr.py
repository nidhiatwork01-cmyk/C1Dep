"""GitHub PR comment publisher (dry-run by default)."""

from __future__ import annotations

from typing import Any

from ci_doctor.publish.base import ProposedEdit, PublishResult
from ci_doctor.schemas import RunResult


def format_diagnosis_comment(result: RunResult) -> str:
    """Format a RunResult into a concise GitHub Markdown comment."""
    lines = [
        "## CI Doctor Diagnosis",
        "",
        f"- **Run ID**: `{result.run_id}`",
        f"- **Status**: `{result.status}`",
    ]
    if result.diagnosis is not None:
        diag = result.diagnosis
        lines.extend(
            [
                f"- **In Scope**: `{diag.in_scope}`",
                f"- **Category**: `{diag.category.value}`",
                f"- **Confidence**: `{diag.confidence:.0%}`",
                "",
                "### Root Cause",
                diag.root_cause,
            ]
        )
        if diag.refusal_reason:
            lines.extend(["", "### Refusal Reason", diag.refusal_reason])
        if diag.proposed_edits:
            lines.extend(["", "### Proposed Minimal Edits"])
            for edit in diag.proposed_edits:
                lines.append(f"- `{edit.file_path}`: {edit.description}")
                if edit.diff:
                    lines.append(f"```diff\n{edit.diff}\n```")
    elif result.error_message:
        lines.extend(["", f"**Error**: {result.error_message}"])

    if result.rejected_edits:
        lines.extend(["", "### Rejected Edits (Safety Guardrail)"])
        for rej in result.rejected_edits:
            lines.append(f"- `{rej.file_path}`: {rej.reason}")

    cost = result.cost
    lines.extend(
        [
            "",
            (
                f"<sub>Cost: {cost.total_tokens} tokens | {cost.tool_calls} tool calls | "
                f"${cost.estimated_dollars:.4f} | {cost.wall_time_seconds:.2f}s</sub>"
            ),
        ]
    )
    return "\n".join(lines)


class GitHubPRPublisher:
    """PRPublisher that posts diagnosis comments to a GitHub PR/issue."""

    def __init__(
        self,
        *,
        repository: str,
        issue_number: int | None = None,
        token: str | None = None,
        api_base_url: str = "https://api.github.com",
        http_client: Any | None = None,
    ) -> None:
        self._repository = repository
        self._issue_number = issue_number
        self._token = token
        self._api_base_url = api_base_url.rstrip("/")
        self._http_client = http_client

    def publish_diagnosis(
        self,
        *,
        run_id: str,
        body_markdown: str,
        edits: list[ProposedEdit] | None = None,
        dry_run: bool = True,
    ) -> PublishResult:
        """Post a comment to GitHub when dry_run=False; otherwise return a dry-run result."""
        target = (
            f"{self._repository}#{self._issue_number}"
            if self._issue_number is not None
            else self._repository
        )
        if dry_run:
            return PublishResult(
                published=False,
                dry_run=True,
                target=target,
                message="Dry-run mode: comment not published (pass --publish to post).",
            )

        if not self._repository or self._issue_number is None:
            msg = "repository and issue_number are required to publish to GitHub."
            raise ValueError(msg)
        if not self._token and self._http_client is None:
            msg = "GITHUB_TOKEN is required to publish to GitHub."
            raise ValueError(msg)

        client = self._http_client
        if client is None:
            try:
                import httpx
            except ImportError as exc:
                msg = "Install the 'github' extra to publish: pip install -e '.[github]'"
                raise ImportError(msg) from exc
            client = httpx.Client(timeout=15.0)

        url = f"{self._api_base_url}/repos/{self._repository}/issues/{self._issue_number}/comments"
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self._token or ''}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        response = client.post(url, headers=headers, json={"body": body_markdown})
        response.raise_for_status()
        return PublishResult(
            published=True,
            dry_run=False,
            target=target,
            message=f"Published diagnosis comment for run {run_id}.",
        )
