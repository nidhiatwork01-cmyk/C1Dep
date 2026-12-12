# ADR 0002: Versioned Markdown Prompt Files

## Context
CI Doctor evaluates multiple agent configurations (`v1_baseline`, `v2_structured`, `v3_specialist`) in its benchmark harness. Embedding long prompt strings inside Python source files clutters code diffs, mixes prompt iteration with logic changes, and makes A/B comparison harder to audit.

## Decision
All agent prompts are stored as versioned Markdown files under `src/ci_doctor/prompts/` (e.g., `v1_baseline.md`, `v2_structured.md`, `v3_specialist.md`) and loaded by name at runtime.

## Consequences
Prompt changes are cleanly isolated in version control, non-code reviewers can read prompts directly, and benchmark setups can select prompt versions declaratively via configuration.
