"""Protocol and result type for agent tools."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ToolResult:
    """Normalized output returned by a tool execution."""

    output: str
    is_error: bool = False


@runtime_checkable
class Tool(Protocol):
    """Interface for tools callable by the troubleshooting agent."""

    @property
    def name(self) -> str:
        """Unique tool name exposed to the model."""
        ...

    @property
    def description(self) -> str:
        """Human-readable description of what the tool does."""
        ...

    @property
    def input_schema(self) -> dict[str, object]:
        """JSON Schema describing accepted arguments."""
        ...

    def run(self, arguments: dict[str, object]) -> ToolResult:
        """Execute the tool with validated arguments."""
        ...
