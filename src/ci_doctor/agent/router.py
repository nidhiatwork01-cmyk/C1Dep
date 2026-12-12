"""Scope router determining whether a CI failure is in-niche or out-of-scope."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ci_doctor.schemas import FailureCategory

_IN_NICHE_PATTERNS: tuple[tuple[re.Pattern[str], FailureCategory, str], ...] = (
    (
        re.compile(r"No module named\s+['\"]([^'\"]+)['\"]"),
        FailureCategory.MISSING_PACKAGE,
        "Missing Python module detected in CI log.",
    ),
    (
        re.compile(r"cannot import name\s+.+from\s+['\"]pydantic['\"]|version mismatch", re.I),
        FailureCategory.VERSION_MISMATCH,
        "Package API/version mismatch detected in CI log.",
    ),
    (
        re.compile(r"KeyError:\s*['\"][A-Z0-9_]+['\"]"),
        FailureCategory.WRONG_ENV_VAR,
        "Missing environment variable KeyError detected.",
    ),
    (
        re.compile(r"requires a different Python|requires-python", re.I),
        FailureCategory.BAD_PYTHON_VERSION,
        "Python version constraint mismatch detected.",
    ),
    (
        re.compile(r"No matching distribution found|Could not find a version", re.I),
        FailureCategory.BROKEN_LOCKFILE,
        "Unresolvable dependency/lockfile pin detected.",
    ),
    (
        re.compile(r"file or directory not found:\s*\S+"),
        FailureCategory.WRONG_PATH,
        "Invalid test/source path detected in CI command.",
    ),
    (
        re.compile(r":\s*command not found\b"),
        FailureCategory.MISCONFIGURED_WORKFLOW,
        "Missing CLI tool in workflow step detected.",
    ),
)

_OUT_OF_SCOPE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?:AssertionError|\bassert\b).*(?:<|>|elapsed|timing|Passed on previous run)",
            re.I | re.S,
        ),
        "Out of scope: timing-dependent flaky test failure.",
    ),
    (
        re.compile(
            r"(?:AssertionError|\bassert\b).*(?:==|!=).*(?:calculate_|test_calculate_)",
            re.I | re.S,
        ),
        "Out of scope: application business-logic AssertionError.",
    ),
    (
        re.compile(
            r"FAILED\s+\S+::test_calculate_\S+.*(?:AssertionError|\bassert\b)",
            re.I | re.S,
        ),
        "Out of scope: application business-logic AssertionError.",
    ),
)


@dataclass(frozen=True, slots=True)
class ScopeDecision:
    """Routing decision for a CI failure log."""

    in_scope: bool
    reason: str
    suggested_category: FailureCategory | None = None


class ScopeRouter:
    """Rule-based scope classifier for Python dependency/env/config failures."""

    def classify(self, log_text: str) -> ScopeDecision:
        """Return whether log_text is in-niche or out-of-scope."""
        for pattern, category, reason in _IN_NICHE_PATTERNS:
            if pattern.search(log_text):
                return ScopeDecision(
                    in_scope=True,
                    reason=reason,
                    suggested_category=category,
                )

        for pattern, reason in _OUT_OF_SCOPE_PATTERNS:
            if pattern.search(log_text):
                return ScopeDecision(
                    in_scope=False,
                    reason=reason,
                    suggested_category=FailureCategory.OUT_OF_SCOPE,
                )

        # Default to allowing the agent to inspect further rather than falsely refusing.
        return ScopeDecision(
            in_scope=True,
            reason="No out-of-scope pattern matched; proceeding with diagnosis.",
            suggested_category=None,
        )
