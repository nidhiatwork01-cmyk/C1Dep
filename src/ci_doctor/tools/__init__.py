"""Agent tool interfaces and registry."""

from ci_doctor.tools.base import Tool, ToolResult
from ci_doctor.tools.registry import ToolRegistry

__all__ = ["Tool", "ToolRegistry", "ToolResult"]
