"""Tool for safely reading repository files within a root directory."""

from __future__ import annotations

from pathlib import Path

from ci_doctor.safety.guards import PathSafetyError, normalize_repo_path
from ci_doctor.tools.base import ToolResult


class ReadFileTool:
    """Tool that reads a repository-relative file with traversal protection."""

    def __init__(self, root_dir: Path, *, max_bytes: int = 16_384) -> None:
        self._root_dir = root_dir.resolve()
        self._max_bytes = max_bytes

    @property
    def name(self) -> str:
        return "read_file"

    @property
    def description(self) -> str:
        return "Read a file inside the repository using a relative path."

    @property
    def input_schema(self) -> dict[str, object]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Repository-relative path to read (e.g. 'pyproject.toml').",
                }
            },
            "required": ["path"],
        }

    def run(self, arguments: dict[str, object]) -> ToolResult:
        raw_path = arguments.get("path")
        if not isinstance(raw_path, str):
            return ToolResult(output="Missing or non-string 'path' argument.", is_error=True)

        try:
            rel_path = normalize_repo_path(raw_path)
        except PathSafetyError as exc:
            return ToolResult(output=str(exc), is_error=True)

        target = (self._root_dir / rel_path).resolve()
        try:
            target.relative_to(self._root_dir)
        except ValueError:
            return ToolResult(output=f"Path escapes repository root: {rel_path}", is_error=True)

        if not target.is_file():
            return ToolResult(output=f"File not found: {rel_path}", is_error=True)

        data = target.read_bytes()
        truncated = len(data) > self._max_bytes
        text = data[: self._max_bytes].decode("utf-8", errors="replace")
        if truncated:
            text += f"\n...[truncated at {self._max_bytes} bytes]"
        return ToolResult(output=text)
