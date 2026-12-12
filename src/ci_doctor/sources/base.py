"""Protocol and data types for CI log sources."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class RunLogs:
    """Logs and metadata for a single failed CI run."""

    run_id: str
    raw_log: str
    repository: str = ""
    workflow_name: str = ""
    branch: str = ""
    commit_sha: str = ""
    metadata: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class LogSource(Protocol):
    """Interface for fetching CI run logs."""

    def fetch_logs(self, run_id: str) -> RunLogs:
        """Fetch logs for the given CI run identifier."""
        ...
