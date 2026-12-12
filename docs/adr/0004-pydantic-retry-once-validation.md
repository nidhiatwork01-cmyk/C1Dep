# ADR 0004: Pydantic Output Validation with Single Retry

## Context
Language models occasionally emit malformed JSON, wrap JSON in prose, or violate schema constraints (for example, proposing file edits on an out-of-scope refusal). Crashing on malformed output breaks CI automation, while infinite retry loops burn token budgets.

## Decision
`DiagnoseAgent` validates every model response against `Diagnosis` (`schemas.py`). On `ValidationError`, it appends the exact validation error to the conversation and performs at most one retry (subject to budget checks). If the second attempt also fails validation, it returns a structured `RunResult(status="validation_failed")` with full cost accounting.

## Consequences
Callers and benchmark runners always receive a typed `RunResult` with accurate cost records, and transient formatting mistakes are recovered without unbounded retries.
