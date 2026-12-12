"""Anthropic Messages API implementation of LLMClient."""

from __future__ import annotations

from typing import Any

from ci_doctor.llm.base import LLMMessage, LLMResponse, TokenUsage, ToolCallRequest


class AnthropicClient:
    """LLMClient backed by the official Anthropic Python SDK."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        client: Any | None = None,
    ) -> None:
        if client is not None:
            self._client = client
            return

        if not api_key:
            msg = "ANTHROPIC_API_KEY is required when no Anthropic client is injected."
            raise ValueError(msg)

        try:
            import anthropic
        except ImportError as exc:
            msg = (
                "Install the 'anthropic' extra to use AnthropicClient: "
                "pip install -e '.[anthropic]'"
            )
            raise ImportError(msg) from exc

        self._client = anthropic.Anthropic(api_key=api_key)

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        max_tokens: int = 2048,
        tools: list[dict[str, object]] | None = None,
    ) -> LLMResponse:
        """Send messages to Anthropic Messages API and normalize the response."""
        system_parts: list[str] = []
        chat_messages: list[dict[str, object]] = []

        for msg in messages:
            if msg.role == "system":
                system_parts.append(msg.content)
            elif msg.role == "tool":
                chat_messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": msg.tool_call_id or "",
                                "content": msg.content,
                            }
                        ],
                    }
                )
            else:
                chat_messages.append({"role": msg.role, "content": msg.content})

        kwargs: dict[str, object] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": chat_messages,
        }
        if system_parts:
            kwargs["system"] = "\n\n".join(system_parts)
        if tools:
            kwargs["tools"] = tools

        raw = self._client.messages.create(**kwargs)

        text_chunks: list[str] = []
        tool_calls: list[ToolCallRequest] = []
        for block in getattr(raw, "content", []):
            block_type = getattr(block, "type", "")
            if block_type == "text":
                text_chunks.append(str(getattr(block, "text", "")))
            elif block_type == "tool_use":
                raw_input = getattr(block, "input", {})
                args = dict(raw_input) if isinstance(raw_input, dict) else {}
                tool_calls.append(
                    ToolCallRequest(
                        id=str(getattr(block, "id", "")),
                        name=str(getattr(block, "name", "")),
                        arguments=args,
                    )
                )

        raw_usage = getattr(raw, "usage", None)
        usage = TokenUsage(
            input_tokens=int(getattr(raw_usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(raw_usage, "output_tokens", 0) or 0),
        )

        return LLMResponse(
            content="\n".join(text_chunks).strip(),
            usage=usage,
            tool_calls=tuple(tool_calls),
            model=str(getattr(raw, "model", model) or model),
        )
