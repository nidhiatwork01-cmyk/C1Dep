"""Local filesystem implementation of LogSource."""

from __future__ import annotations

from pathlib import Path

from ci_doctor.sources.base import RunLogs


class FileLogSource:
    """LogSource that reads CI logs from a local file path."""

    def __init__(
        self,
        log_path: Path,
        *,
        repository: str = "",
        workflow_name: str = "",
        branch: str = "",
    ) -> None:
        self._log_path = log_path
        self._repository = repository
        self._workflow_name = workflow_name
        self._branch = branch

    def fetch_logs(self, run_id: str) -> RunLogs:
        """Read log text from disk and return RunLogs."""
        raw_log = self._log_path.read_text(encoding="utf-8", errors="replace")
        return RunLogs(
            run_id=run_id,
            raw_log=raw_log,
            repository=self._repository,
            workflow_name=self._workflow_name,
            branch=self._branch,
        )
