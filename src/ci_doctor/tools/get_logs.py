"""Tool for fetching redacted CI run logs via a LogSource."""

from __future__ import annotations

from ci_doctor.safety.guards import wrap_untrusted_log
from ci_doctor.safety.redact import redact_logs
from ci_doctor.sources.base import LogSource
from ci_doctor.tools.base import ToolResult


class GetLogsTool:
    """Tool that fetches and redacts logs for a given CI run_id."""

    def __init__(self, log_source: LogSource) -> None:
        self._log_source = log_source

    @property
    def name(self) -> str:
        return "get_logs"

    @property
    def description(self) -> str:
        return "Fetch redacted CI failure logs for a given run_id."

    @property
    def input_schema(self) -> dict[str, object]:
        return {
            "type": "object",
            "properties": {
                "run_id": {
                    "type": "string",
                    "description": "CI run identifier to fetch logs for.",
                }
            },
            "required": ["run_id"],
        }

    def run(self, arguments: dict[str, object]) -> ToolResult:
        raw_run_id = arguments.get("run_id")
        if not isinstance(raw_run_id, str) or not raw_run_id.strip():
            return ToolResult(output="Invalid or missing 'run_id' argument.", is_error=True)

        try:
            logs = self._log_source.fetch_logs(raw_run_id.strip())
        except Exception as exc:
            return ToolResult(output=f"Failed to fetch logs: {exc}", is_error=True)

        redacted = redact_logs(logs.raw_log)
        return ToolResult(output=wrap_untrusted_log(redacted.text))
