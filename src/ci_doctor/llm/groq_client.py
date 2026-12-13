"""Groq OpenAI-compatible Chat Completions implementation of LLMClient."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from ci_doctor.llm.base import LLMMessage, LLMResponse, TokenUsage, ToolCallRequest

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"

PostJsonFn = Callable[[str, dict[str, str], dict[str, object]], dict[str, Any]]


def _default_post_json(
    url: str, headers: dict[str, str], body: dict[str, object]
) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30.0) as resp:
            data: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
            return data
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        msg = f"Groq API error {exc.code}: {detail}"
        raise RuntimeError(msg) from exc


class GroqClient:
    """LLMClient backed by Groq's OpenAI-compatible Chat Completions API."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = GROQ_CHAT_URL,
        post_json: PostJsonFn | None = None,
    ) -> None:
        if not api_key and post_json is None:
            msg = "GROQ_API_KEY is required when no transport is injected."
            raise ValueError(msg)
        self._api_key = api_key or ""
        self._base_url = base_url
        self._post_json = post_json if post_json is not None else _default_post_json

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        model: str,
        max_tokens: int = 2048,
        tools: list[dict[str, object]] | None = None,
    ) -> LLMResponse:
        """Send messages to Groq Chat Completions API and normalize the response."""
        chat_messages: list[dict[str, object]] = []
        for msg in messages:
            if msg.role == "tool":
                chat_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.tool_call_id or "",
                        "name": msg.tool_name or "",
                        "content": msg.content,
                    }
                )
            elif msg.role == "assistant" and msg.tool_calls:
                chat_messages.append(
                    {
                        "role": "assistant",
                        "content": msg.content,
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for tc in msg.tool_calls
                        ],
                    }
                )
            else:
                chat_messages.append({"role": msg.role, "content": msg.content})

        body: dict[str, object] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": chat_messages,
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "parameters": t.get("input_schema", {"type": "object"}),
                    },
                }
                for t in tools
            ]

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": "ci-doctor/0.1.0",
        }
        raw = self._post_json(self._base_url, headers, body)

        choice = (raw.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = str(message.get("content") or "").strip()

        tool_calls: list[ToolCallRequest] = []
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            tool_calls.append(
                ToolCallRequest(
                    id=str(tc.get("id", "")),
                    name=str(fn.get("name", "")),
                    arguments=args if isinstance(args, dict) else {},
                )
            )

        raw_usage = raw.get("usage") or {}
        usage = TokenUsage(
            input_tokens=int(raw_usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(raw_usage.get("completion_tokens", 0) or 0),
        )
        return LLMResponse(
            content=content,
            usage=usage,
            tool_calls=tuple(tool_calls),
            model=str(raw.get("model", model) or model),
        )
