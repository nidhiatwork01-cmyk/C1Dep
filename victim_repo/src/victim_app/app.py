"""Config loader and pricing helpers for victim_app."""

from __future__ import annotations

import os

import yaml
from pydantic import BaseModel


class AppConfig(BaseModel):
    """Minimal application configuration."""

    app_env: str
    timeout_seconds: int = 30


def load_app_config(yaml_text: str) -> AppConfig:
    """Parse YAML config and combine with APP_ENV environment variable."""
    data = yaml.safe_load(yaml_text) or {}
    env_name = os.environ["APP_ENV"]
    timeout = int(data.get("timeout_seconds", 30))
    return AppConfig(app_env=env_name, timeout_seconds=timeout)


def calculate_discount(price: float, percent: float) -> float:
    """Return discounted price."""
    return price * (1.0 - percent / 100.0)
