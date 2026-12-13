"""Protocol and data types for LLM clients."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ToolCallRequest:
    """A tool invocation requested by the model."""

    id: str
    name: str
    arguments: dict[str, object]


@dataclass(frozen=True, slots=True)
class LLMMessage:
    """A single chat message exchanged with an LLM."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_call_id: str | None = None
    tool_name: str | None = None
    tool_calls: tuple[ToolCallRequest, ...] = ()


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Token counts reported by an LLM provider."""

    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """Normalized response returned by any LLMClient implementation."""

    content: str
    usage: TokenUsage = field(default_factory=TokenUsage)
    tool_calls: tuple[ToolCallRequest, ...] = ()
    model: str = ""


@runtime_checkable
class LLMClient(Protocol):
    """Interface for language model providers."""

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        max_tokens: int = 2048,
        tools: list[dict[str, object]] | None = None,
    ) -> LLMResponse:
        """Send messages to the model and return a normalized response."""
        ...
