# CI Doctor

> **An offline-testable, guardrail-first troubleshooting agent that diagnoses failed Python GitHub Actions runs—and knows when to say _"out of scope"_ instead of hallucinating.**

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![mypy strict](https://img.shields.io/badge/mypy-strict-brightgreen.svg)](https://mypy-lang.org/)
[![ruff](https://img.shields.io/badge/linter-ruff-purple.svg)](https://docs.astral.sh/ruff/)
[![Tests: Offline](https://img.shields.io/badge/tests-54%20passing%20offline-success.svg)](#launch--see-it-run)

---

## Why CI Doctor?

Generic coding assistants try to fix **everything**—including flaky timing tests and business-logic bugs—often proposing risky edits to unrelated files.

**CI Doctor** takes a **narrow-niche, high-trust** approach:
- **In-Niche (Fixes Proposed)**: `missing_package`, `version_mismatch`, `wrong_env_var`, `bad_python_version`, `broken_lockfile`, `wrong_path`, `misconfigured_workflow`.
- **Out-of-Scope (Explicit Refusal)**: Flaky tests and application logic bugs (`out_of_scope` with zero proposed edits).

### Benchmark Snapshot (10 Planted Bugs × 3 Repeats = 30 Runs/Setup)

| Setup | Root-Cause Acc | Fix Pass Rate | Out-of-Scope Refusal | Avg Tools | Avg Tokens | Total $ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **C: Specialist + RAG + Tools** | **100.0%** | **87.5%** | **100.0%** | 1.60 | 512 | $0.0864 |
| B: Structured Prompt | 70.0% | 87.5% | 100.0% | 0.00 | 305 | $0.0581 |
| D: General Agent + Tools | 30.0% | 87.5% | 50.0% | 1.00 | 640 | $0.1080 |
| A: Baseline (no tools) | 30.0% | 75.0% | 100.0% | 0.00 | 305 | $0.0581 |
| GitHub Copilot (manual) | 75.0% | 62.5% | 50.0% | 0.00 | 0 | $0.0000 |

> Full per-case breakdown & failure analysis: [docs/results.md](docs/results.md).

---

## Architecture

Every external boundary (`LLMClient`, `Tool`, `Retriever`, `LogSource`, `PRPublisher`) sits behind a `typing.Protocol` in its own `base.py` module, enabling 100% offline testing with `FakeLLM` and in-memory fakes.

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

---

## Safety & Cost Guardrails

| Guardrail | How It Works | Where |
| --- | --- | --- |
| **Secret Redaction** | Strips GitHub tokens, API keys, AWS keys, Bearer tokens, and emails before any LLM call | [`safety/redact.py`](src/ci_doctor/safety/redact.py) |
| **Prompt-Injection Framing** | Wraps logs in `<untrusted_ci_log>` delimiters; tested against `"ignore previous instructions"` | [`safety/guards.py`](src/ci_doctor/safety/guards.py) |
| **File Allowlist & Path Traversal** | Blocks `..`, absolute paths, and edits to files not in the failing log or explicit allowlist | [`safety/guards.py`](src/ci_doctor/safety/guards.py) |
| **Hard Budget Caps** | Stops and returns a partial `RunResult` if `max_tool_calls`, `max_tokens`, or `max_dollars` is hit | [`cost/tracker.py`](src/ci_doctor/cost/tracker.py) |
| **Dry-Run by Default** | Never posts to GitHub unless `--publish` is explicitly passed | [`publish/github_pr.py`](src/ci_doctor/publish/github_pr.py) |
| **Structured Observability** | Every log line is JSON tagged with `run_id`; every run emits a `CostRecord` | [`logging.py`](src/ci_doctor/logging.py) |

---

## Launch & See It Run

### 1. Setup (1-time)

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

**Linux / macOS:**
```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

### 2. Launch the Interactive Web Dashboard (No PowerShell Needed)

- **Windows**: Double-click **`Launch CI Doctor.bat`** in the project folder.
- **Or from any terminal**: `ci-doctor ui` (opens `http://127.0.0.1:8765` in your browser).

You can pick any of the 10 benchmark cases (or paste your own log / prompt-injection test), run Specialist + RAG + Tools or Baseline, and inspect the diagnosis, redacted secrets, blocked edits, cost breakdown, and benchmark table live.

### 3. Run the CLI Demo (Optional)

```bash
python scripts/demo.py
```

### 3. Run the Full Quality Suite & Benchmark

```bash
# Lint + mypy --strict + 54 offline unit/integration tests
python tasks.py check          # (or: make check)

# Run all 4 setups (A-D) x 10 cases x 3 repeats = 120 runs offline
python -m evals.runner --all --offline
python -m evals.report evals/results/eval_*.json
```

### 4. Run Against a Real LLM (Optional)

```bash
python -m pip install -e ".[anthropic,github]"
export CIDOCTOR_MODEL=claude-sonnet-4-20250514
export ANTHROPIC_API_KEY="your-key"
ci-doctor diagnose --log-file evals/cases/case_01_missing_package/log.txt --prompt v3_specialist
```

---

## Lessons Learned
1. **Scope routing saves tokens and stops hallucinated fixes**: Catching flaky tests and logic `AssertionError`s before the LLM loop makes out-of-scope refusal deterministic at zero token cost.
2. **Code-enforced guardrails beat prompt-only rules**: Redacting credentials, framing untrusted logs, and filtering `proposed_edits` in Python guarantees safety even when logs contain adversarial instructions.
3. **Splitting `base.py` Protocols keeps CI fast**: Separating `Protocol` definitions from heavy optional SDKs (`anthropic`, `chromadb`, `mcp`) keeps unit tests instant and dependency-light.
4. **Single-retry Pydantic validation stabilizes automation**: Feeding the exact `ValidationError` back once recovers formatting slips without risking runaway retry loops.

---

## How to Extend (Without Touching `agent/core.py`)

- **Add a new tool (<50 lines)**: Implement `ci_doctor.tools.base.Tool` (see [`check_python_version.py`](src/ci_doctor/tools/check_python_version.py), 34 lines) and register it on `ToolRegistry`. Both `DiagnoseAgent` and `MCPServerAdapter` expose it automatically.
- **Add a new LLM provider (<50 lines)**: Implement `ci_doctor.llm.base.LLMClient` (see [`openai_stub.py`](src/ci_doctor/llm/openai_stub.py), 26 lines) and inject it into `DiagnoseAgent`.

---

## Documentation & ADRs
- [Architecture Overview](docs/architecture.md)
- [Benchmark Results & Failure Analysis](docs/results.md)
- [ADR 0001: `src` Layout and `Protocol`-Based DI](docs/adr/0001-src-layout-and-di-protocols.md)
- [ADR 0002: Versioned Markdown Prompt Files](docs/adr/0002-versioned-markdown-prompts.md)
- [ADR 0003: Code-Enforced Safety Guardrails and Budget Caps](docs/adr/0003-safety-guards-and-budget-caps.md)
- [ADR 0004: Pydantic Output Validation with Single Retry](docs/adr/0004-pydantic-retry-once-validation.md)
- [ADR 0005: Victim Repo Bug Layout and Offline Eval Harness](docs/adr/0005-victim-repo-and-offline-eval-harness.md)
- [ADR 0006: Exposing `ToolRegistry` Over MCP via an Adapter](docs/adr/0006-mcp-tool-adapter.md)
