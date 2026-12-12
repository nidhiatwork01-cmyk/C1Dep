# ADR 0003: Code-Enforced Safety Guardrails and Budget Caps

## Context
CI logs come from untrusted pull requests and third-party build output, which may contain leaked credentials or prompt-injection payloads (e.g., "ignore previous instructions"). Relying solely on system-prompt wording to prevent secret leakage, arbitrary file edits, or runaway token spend is brittle.

## Decision
All safety and cost controls are enforced deterministically in Python (`safety/redact.py`, `safety/guards.py`, `cost/tracker.py`): logs are redacted before reaching any `LLMClient`, framed inside `<untrusted_ci_log>` delimiters, proposed edits are filtered against path-traversal rules and a log-derived/explicit file allowlist, and hard per-run caps (`max_tool_calls`, `max_tokens`, `max_dollars`) abort execution with a partial `RunResult` when reached.

## Consequences
Even if a model is misled by adversarial log content or loops on tool calls, it cannot leak redacted secrets, propose edits to out-of-bounds files, or exceed the configured dollar/token budget.
