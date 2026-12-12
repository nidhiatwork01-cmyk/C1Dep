"""Offline unit tests for AnthropicClient using an injected stub SDK client."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from ci_doctor.llm.anthropic_client import AnthropicClient
from ci_doctor.llm.base import LLMClient, LLMMessage


class _FakeMessagesResource:
    def __init__(self) -> None:
        self.last_kwargs: dict[str, object] = {}

    def create(self, **kwargs: object) -> object:
        self.last_kwargs = kwargs
        return SimpleNamespace(
            model=kwargs["model"],
            content=[
                SimpleNamespace(type="text", text='{"in_scope": true}'),
                SimpleNamespace(
                    type="tool_use",
                    id="call_1",
                    name="read_file",
                    input={"path": "pyproject.toml"},
                ),
            ],
            usage=SimpleNamespace(input_tokens=111, output_tokens=22),
        )


@pytest.mark.unit
def test_anthropic_client_requires_api_key_without_injected_client() -> None:
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        AnthropicClient(api_key=None)


@pytest.mark.unit
def test_anthropic_client_translates_messages_and_response() -> None:
    messages_api = _FakeMessagesResource()
    fake_sdk = SimpleNamespace(messages=messages_api)
    client = AnthropicClient(client=fake_sdk)

    assert isinstance(client, LLMClient)

    resp = client.generate(
        [
            LLMMessage(role="system", content="You are CI Doctor."),
            LLMMessage(role="user", content="Diagnose log"),
            LLMMessage(role="tool", content="file contents", tool_call_id="call_0"),
        ],
        model="claude-test-model",
        max_tokens=1024,
    )

    assert messages_api.last_kwargs["system"] == "You are CI Doctor."
    assert messages_api.last_kwargs["model"] == "claude-test-model"
    assert resp.content == '{"in_scope": true}'
    assert resp.usage.input_tokens == 111
    assert resp.usage.output_tokens == 22
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "read_file"
    assert resp.tool_calls[0].arguments == {"path": "pyproject.toml"}
