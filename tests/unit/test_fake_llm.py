"""Unit tests for FakeLLM."""

from __future__ import annotations

import pytest

from ci_doctor.llm.base import LLMClient, LLMMessage, LLMResponse, TokenUsage
from ci_doctor.llm.fake import FakeLLM


@pytest.mark.unit
def test_fake_llm_satisfies_protocol_and_records_calls() -> None:
    llm = FakeLLM(
        responses=[
            LLMResponse(content='{"ok": true}', usage=TokenUsage(120, 30)),
        ]
    )
    assert isinstance(llm, LLMClient)

    msg = LLMMessage(role="user", content="diagnose this")
    resp = llm.generate([msg], model="test-model", max_tokens=512)

    assert resp.content == '{"ok": true}'
    assert resp.model == "test-model"
    assert resp.usage == TokenUsage(120, 30)
    assert len(llm.calls) == 1
    assert llm.calls[0].max_tokens == 512


@pytest.mark.unit
def test_fake_llm_raises_when_exhausted() -> None:
    llm = FakeLLM(responses=[])
    with pytest.raises(RuntimeError, match="exhausted"):
        llm.generate([LLMMessage(role="user", content="hi")], model="test-model")


@pytest.mark.unit
def test_fake_llm_responder_callback() -> None:
    def echo(messages: list[LLMMessage], model: str) -> LLMResponse:
        return LLMResponse(content=f"{model}:{messages[-1].content}")

    llm = FakeLLM(responder=echo)
    resp = llm.generate([LLMMessage(role="user", content="ping")], model="m1")
    assert resp.content == "m1:ping"
    assert resp.model == "m1"
