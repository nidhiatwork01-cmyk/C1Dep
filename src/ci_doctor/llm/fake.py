"""In-memory FakeLLM implementation for offline testing and evaluations."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ci_doctor.llm.base import LLMMessage, LLMResponse, TokenUsage


@dataclass(frozen=True, slots=True)
class RecordedLLMCall:
    """Captured invocation details for test assertions."""

    messages: list[LLMMessage]
    model: str
    max_tokens: int
    tools: list[dict[str, object]] | None


ResponseResponder = Callable[[list[LLMMessage], str], LLMResponse]


class FakeLLM:
    """Deterministic offline LLMClient backed by scripted responses or a callback."""

    def __init__(
        self,
        responses: Sequence[LLMResponse] | None = None,
        *,
        responder: ResponseResponder | None = None,
    ) -> None:
        if responses is not None and responder is not None:
            msg = "Provide either responses or responder, not both."
            raise ValueError(msg)
        self._responses: list[LLMResponse] = list(responses) if responses is not None else []
        self._responder = responder
        self._index = 0
        self.calls: list[RecordedLLMCall] = []

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        max_tokens: int = 2048,
        tools: list[dict[str, object]] | None = None,
    ) -> LLMResponse:
        """Record the call and return the next scripted or computed response."""
        self.calls.append(
            RecordedLLMCall(
                messages=list(messages),
                model=model,
                max_tokens=max_tokens,
                tools=list(tools) if tools is not None else None,
            )
        )

        if self._responder is not None:
            response = self._responder(messages, model)
            if not response.model:
                return LLMResponse(
                    content=response.content,
                    usage=response.usage,
                    tool_calls=response.tool_calls,
                    model=model,
                )
            return response

        if self._index >= len(self._responses):
            msg = f"FakeLLM exhausted after {self._index} call(s)."
            raise RuntimeError(msg)

        response = self._responses[self._index]
        self._index += 1
        if not response.model:
            return LLMResponse(
                content=response.content,
                usage=response.usage if response.usage != TokenUsage() else TokenUsage(10, 10),
                tool_calls=response.tool_calls,
                model=model,
            )
        return response
