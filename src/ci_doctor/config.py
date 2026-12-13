"""Application configuration via pydantic-settings (no global state)."""

from __future__ import annotations

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="CIDOCTOR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    model: str = Field(
        default="",
        description="LLM model identifier (read from CIDOCTOR_MODEL).",
    )
    anthropic_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("ANTHROPIC_API_KEY", "CIDOCTOR_ANTHROPIC_API_KEY"),
    )
    groq_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("GROQ_API_KEY", "CIDOCTOR_GROQ_API_KEY"),
    )
    github_token: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("GITHUB_TOKEN", "CIDOCTOR_GITHUB_TOKEN"),
    )

    max_tool_calls: int = Field(default=10, ge=1)
    max_tokens: int = Field(default=20_000, ge=1)
    max_dollars: float = Field(default=0.25, gt=0.0)
    publish: bool = Field(default=False)


def load_settings() -> Settings:
    """Create a fresh Settings instance from the current environment."""
    return Settings()
