"""Tool for inspecting requires-python in pyproject.toml (extensibility demo)."""

from __future__ import annotations

import tomllib
from pathlib import Path

from ci_doctor.tools.base import ToolResult


class CheckPythonVersionTool:
    """Read requires-python constraint from a repository's pyproject.toml."""

    def __init__(self, root_dir: Path) -> None:
        self._root_dir = root_dir.resolve()

    @property
    def name(self) -> str:
        return "check_python_version"

    @property
    def description(self) -> str:
        return "Read the requires-python constraint from pyproject.toml."

    @property
    def input_schema(self) -> dict[str, object]:
        return {
            "type": "object",
            "properties": {
                "manifest": {
                    "type": "string",
                    "description": "Manifest filename to inspect (default: pyproject.toml).",
                    "default": "pyproject.toml",
                }
            },
        }

    def run(self, arguments: dict[str, object]) -> ToolResult:
        pyproject = self._root_dir / "pyproject.toml"
        if not pyproject.is_file():
            return ToolResult(output="pyproject.toml not found.", is_error=True)
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        req = data.get("project", {}).get("requires-python", "unspecified")
        return ToolResult(output=f"requires-python = {req!r}")
