"""Unit tests for pydantic-settings configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from ci_doctor.config import load_settings


@pytest.mark.unit
def test_load_settings_defaults_without_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CIDOCTOR_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    settings = load_settings()
    assert settings.model == ""
    assert settings.anthropic_api_key is None
    assert settings.github_token is None
    assert settings.publish is False
    assert settings.max_tool_calls == 10


@pytest.mark.unit
def test_load_settings_reads_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CIDOCTOR_MODEL", "custom-model-v1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-secret")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_testtoken123456789012345")
    monkeypatch.setenv("CIDOCTOR_MAX_TOOL_CALLS", "5")
    monkeypatch.setenv("CIDOCTOR_MAX_DOLLARS", "0.50")
    monkeypatch.setenv("CIDOCTOR_PUBLISH", "true")

    settings = load_settings()
    assert settings.model == "custom-model-v1"
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == "sk-ant-test-secret"
    assert settings.github_token is not None
    assert settings.github_token.get_secret_value() == "ghp_testtoken123456789012345"
    assert settings.max_tool_calls == 5
    assert settings.max_dollars == 0.50
    assert settings.publish is True
