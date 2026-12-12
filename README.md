# CI Doctor

A specialized troubleshooting agent that diagnoses failed Python GitHub Actions runs (dependency, environment, and configuration failures) and proposes minimal, verified fixes.

## Niche & Scope
- **In-scope**: Missing or mismatched packages (`missing_package`, `version_mismatch`), wrong environment variables (`wrong_env_var`), bad Python versions (`bad_python_version`), broken lockfiles (`broken_lockfile`), wrong paths (`wrong_path`), and misconfigured workflow steps (`misconfigured_workflow`).
- **Out-of-scope**: Flaky tests and application logic bugs (`out_of_scope`). CI Doctor explicitly refuses these instead of guessing.

## Architecture

```mermaid
flowchart LR
    Log["CI LogSource"] --> Redact["safety/redact.py (Strip Secrets)"]
    Redact --> Router["agent/router.py (Scope Check)"]
    Router -->|Out-of-Scope| Refuse["RunResult (Refusal + Cost)"]
    Router -->|In-Niche| Agent["agent/core.py (DiagnoseAgent)"]
    Agent <-->|LLMClient Protocol| LLM["AnthropicClient / FakeLLM / OpenAIStub"]
    Agent <-->|ToolRegistry / MCP| Tools["get_logs, read_file, search_failures"]
    Tools <--> RAG["rag/store.py (InMemory / Chroma)"]
    Agent --> Guards["safety/guards.py (Allowlist + Budget)"]
    Guards --> Publish["publish/github_pr.py (Dry-Run Default)"]
```

## Local Setup & Quality Checks

```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1

python -m pip install -e ".[dev]"
```

Run lint, strict type-checking (`mypy --strict`), and offline tests:

```bash
# Linux / macOS / CI:
make check

# Cross-platform / Windows:
python tasks.py check
```

## Demo & CLI Usage

Run the offline end-to-end demo (no API keys required):

```bash
python scripts/demo.py
```

Diagnose a log file with the CLI (dry-run is the default; `--publish` is required to post a GitHub PR comment):

```bash
export CIDOCTOR_MODEL=claude-sonnet-4-20250514
export ANTHROPIC_API_KEY=...
ci-doctor diagnose --log-file evals/cases/case_01_missing_package/log.txt --prompt v3_specialist
```

## Benchmark Evaluation

Run all setups A–D (3 repeats x 10 cases = 30 runs per setup) and generate the Markdown comparison table (including the manual GitHub Copilot row from `evals/manual/copilot_results.json`):

```bash
python -m evals.runner --all --offline
python -m evals.report evals/results/eval_*.json > docs/results.md
```

See [docs/results.md](docs/results.md) for the latest benchmark table and failure analysis.

## Lessons Learned
1. **Scope routing saves cost and prevents hallucinated fixes**: Filtering out flaky tests and business-logic `AssertionError`s before the LLM loop avoids wasted tokens and keeps out-of-scope refusal deterministic.
2. **Code-enforced guardrails beat prompt-only rules**: Redacting tokens/emails, wrapping logs in `<untrusted_ci_log>`, and filtering `proposed_edits` against log-mentioned/allowlisted paths in Python guarantees safety even under prompt injection.
3. **Separating `base.py` Protocols keeps tests fast**: Putting `LLMClient`, `Tool`, `Retriever`, `LogSource`, and `PRPublisher` in dedicated `base.py` modules prevents importing heavy optional SDKs (`anthropic`, `chromadb`, `mcp`) during unit tests.
4. **Single-retry Pydantic validation stabilizes automation**: Returning the exact `ValidationError` once recovers formatting slips without risking unbounded retry spend.

## How to Extend (Without Touching `agent/core.py`)

### Add a New Tool
1. Implement the `Tool` protocol (`name`, `description`, `input_schema`, `run`) in a new module under `src/ci_doctor/tools/`—see [src/ci_doctor/tools/check_python_version.py](src/ci_doctor/tools/check_python_version.py) (34 lines).
2. Register it on `ToolRegistry` (`registry.register(CheckPythonVersionTool(repo_dir))`). `DiagnoseAgent` and `MCPServerAdapter` pick it up automatically.

### Add a New LLM Provider
1. Implement the `LLMClient` protocol (`generate(...) -> LLMResponse`) in a new module under `src/ci_doctor/llm/`—see [src/ci_doctor/llm/openai_stub.py](src/ci_doctor/llm/openai_stub.py) (26 lines).
2. Pass it to `DiagnoseAgent(llm=..., settings=...)` with `CIDOCTOR_MODEL` set in the environment.

## Documentation & ADRs
- [Architecture](docs/architecture.md)
- [Benchmark Results](docs/results.md)
- [ADR 0001: `src` Layout and `Protocol`-Based DI](docs/adr/0001-src-layout-and-di-protocols.md)
- [ADR 0002: Versioned Markdown Prompt Files](docs/adr/0002-versioned-markdown-prompts.md)
- [ADR 0003: Code-Enforced Safety Guardrails and Budget Caps](docs/adr/0003-safety-guards-and-budget-caps.md)
- [ADR 0004: Pydantic Output Validation with Single Retry](docs/adr/0004-pydantic-retry-once-validation.md)
- [ADR 0005: Victim Repo Bug Layout and Offline Eval Harness](docs/adr/0005-victim-repo-and-offline-eval-harness.md)
- [ADR 0006: Exposing `ToolRegistry` Over MCP via an Adapter](docs/adr/0006-mcp-tool-adapter.md)
