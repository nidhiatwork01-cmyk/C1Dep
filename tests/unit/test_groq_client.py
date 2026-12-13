"""Offline unit tests for GroqClient."""

from __future__ import annotations

from typing import Any

import pytest

from ci_doctor.llm.base import LLMClient, LLMMessage
from ci_doctor.llm.groq_client import GroqClient


@pytest.mark.unit
def test_groq_client_requires_api_key_without_transport() -> None:
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        GroqClient(api_key=None)


@pytest.mark.unit
def test_groq_client_translates_messages_tools_and_usage() -> None:
    captured: list[dict[str, Any]] = []

    def fake_post(url: str, headers: dict[str, str], body: dict[str, object]) -> dict[str, Any]:
        captured.append({"url": url, "headers": headers, "body": body})
        return {
            "model": body["model"],
            "choices": [
                {
                    "message": {
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "call_groq_1",
                                "type": "function",
                                "function": {
                                    "name": "read_file",
                                    "arguments": '{"path": "pyproject.toml"}',
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 95, "completion_tokens": 24},
        }

    client = GroqClient(api_key="gsk_test_key", post_json=fake_post)
    assert isinstance(client, LLMClient)

    resp = client.generate(
        [
            LLMMessage(role="system", content="You are CI Doctor."),
            LLMMessage(role="user", content="Diagnose log"),
        ],
        model="llama-3.3-70b-versatile",
        tools=[
            {
                "name": "read_file",
                "description": "Read a file",
                "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}},
            }
        ],
    )

    assert captured[0]["headers"]["Authorization"] == "Bearer gsk_test_key"
    assert resp.usage.input_tokens == 95
    assert resp.usage.output_tokens == 24
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "read_file"
    assert resp.tool_calls[0].arguments == {"path": "pyproject.toml"}
