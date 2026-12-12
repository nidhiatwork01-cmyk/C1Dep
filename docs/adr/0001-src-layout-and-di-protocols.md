# ADR 0001: `src` Layout and `Protocol`-Based Dependency Injection

## Context
CI Doctor integrates with external services (Anthropic API, ChromaDB, GitHub API, MCP) that are slow, non-deterministic, or require credentials. We also want the test suite to run offline under `mypy --strict` without importing heavy optional dependencies when only interfaces are needed.

## Decision
We use a `src/ci_doctor` package layout and place every external boundary behind a `typing.Protocol` in its own `base.py` module (`llm/base.py`, `tools/base.py`, `rag/base.py`, `sources/base.py`, `publish/base.py`). Heavy libraries (`anthropic`, `chromadb`, `mcp`, `matplotlib`, `httpx`) are declared as optional extras in `pyproject.toml`, and implementations live in separate modules injected at runtime.

## Consequences
Importing any `Protocol` stays fast and dependency-free, unit and integration tests can substitute in-memory fakes with zero API keys, and new providers or tools can be added without modifying `agent/core.py`.
