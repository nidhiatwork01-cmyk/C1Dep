"""Unit tests for victim_app."""

from __future__ import annotations

import pytest

from victim_app.app import calculate_discount, load_app_config


def test_load_app_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    cfg = load_app_config("timeout_seconds: 15\n")
    assert cfg.app_env == "test"
    assert cfg.timeout_seconds == 15


def test_calculate_discount() -> None:
    assert calculate_discount(100.0, 20.0) == 80.0
