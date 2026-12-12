"""Redact tokens, secrets, and email addresses from CI logs before LLM calls."""

from __future__ import annotations

import re
from dataclasses import dataclass

_REDACTION_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "github_token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
        "[REDACTED:GITHUB_TOKEN]",
    ),
    (
        "anthropic_key",
        re.compile(r"\bsk-ant-[A-Za-z0-9_-]{16,}\b"),
        "[REDACTED:API_KEY]",
    ),
    (
        "api_key_sk",
        re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
        "[REDACTED:API_KEY]",
    ),
    (
        "aws_access_key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "[REDACTED:AWS_KEY]",
    ),
    (
        "bearer_token",
        re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/=-]{12,}"),
        r"\1[REDACTED:TOKEN]",
    ),
    (
        "env_secret",
        re.compile(
            r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|API_KEY|PASSWD)[A-Z0-9_]*\s*[=:]\s*)"
            r"(['\"]?)([^\s'\"]{6,})\2"
        ),
        r"\1[REDACTED:SECRET]",
    ),
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED:EMAIL]",
    ),
)


@dataclass(frozen=True, slots=True)
class RedactionResult:
    """Redacted log text plus counts of redacted items by category."""

    text: str
    counts: dict[str, int]

    @property
    def total_redacted(self) -> int:
        """Total number of sensitive matches replaced."""
        return sum(self.counts.values())


def redact_logs(raw_log: str) -> RedactionResult:
    """Strip tokens, API keys, passwords, and emails from raw CI logs."""
    text = raw_log
    counts: dict[str, int] = {}
    for label, pattern, replacement in _REDACTION_PATTERNS:
        text, num_subs = pattern.subn(replacement, text)
        if num_subs > 0:
            counts[label] = num_subs
    return RedactionResult(text=text, counts=counts)
