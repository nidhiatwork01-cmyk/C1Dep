"""Protocol and data types for publishing diagnoses and fixes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ProposedEdit:
    """A single file edit proposed by CI Doctor."""

    file_path: str
    description: str
    diff: str = ""


@dataclass(frozen=True, slots=True)
class PublishResult:
    """Outcome of publishing a diagnosis (dry-run or live)."""

    published: bool
    dry_run: bool
    target: str
    message: str = ""


@runtime_checkable
class PRPublisher(Protocol):
    """Interface for publishing diagnosis comments or pull requests."""

    def publish_diagnosis(
        self,
        *,
        run_id: str,
        body_markdown: str,
        edits: list[ProposedEdit] | None = None,
        dry_run: bool = True,
    ) -> PublishResult:
        """Publish a diagnosis comment or PR (dry-run by default)."""
        ...
