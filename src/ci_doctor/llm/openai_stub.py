"""Minimal OpenAI-compatible LLMClient stub (extensibility demo)."""

from __future__ import annotations

from ci_doctor.llm.base import LLMMessage, LLMResponse, TokenUsage


class OpenAIStubClient:
    """Stub LLMClient demonstrating provider swap without touching agent/core.py."""

    def __init__(self, *, canned_content: str = "{}") -> None:
        self._canned_content = canned_content

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        max_tokens: int = 2048,
        tools: list[dict[str, object]] | None = None,
    ) -> LLMResponse:
        """Return a normalized LLMResponse using the configured model name."""
        prompt_chars = sum(len(m.content) for m in messages)
        return LLMResponse(
            content=self._canned_content,
            usage=TokenUsage(input_tokens=max(1, prompt_chars // 4), output_tokens=32),
            model=model,
        )
