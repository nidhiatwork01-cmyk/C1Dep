# CI Doctor Architecture

CI Doctor is a specialized troubleshooting agent that diagnoses failed Python GitHub Actions runs (dependency, environment, and configuration failures) and proposes minimal fixes.

## Core Design Principles

1. **Correctness & Schema Validation**: Every agent diagnosis is validated against a Pydantic schema. Invalid model output triggers one retry and then a clean structured failure—never an unhandled crash.
2. **Dependency Injection Behind Protocols**: All external boundaries live behind `typing.Protocol` interfaces in dedicated `base.py` modules so importing an interface never pulls in heavy third-party dependencies (`anthropic`, `chromadb`, `mcp`, `httpx`):
   - `ci_doctor.llm.base.LLMClient`
   - `ci_doctor.tools.base.Tool`
   - `ci_doctor.rag.base.Retriever`
   - `ci_doctor.sources.base.LogSource`
   - `ci_doctor.publish.base.PRPublisher`
3. **Offline-First Testing**: Every external boundary has an in-memory fake (`FakeLLM`, in-memory `LogSource`/`Retriever`/`PRPublisher`) so `lint`, `typecheck`, and `test` run completely offline with zero API keys.
4. **Defense-in-Depth Safety & Cost Controls**:
   - CI logs are treated as untrusted input and redacted (tokens, keys, emails) before reaching the LLM.
   - Tool execution enforces path-traversal blocks, file allowlists (files present in the failing log or explicit allowlist), and max tool-call / token / dollar budgets.
   - Publishing is dry-run by default; writing to GitHub requires an explicit `--publish` flag.
   - Every run emits structured JSON logs tagged with `run_id` and a cost record.
5. **Versioned Prompts**: System prompts live in `src/ci_doctor/prompts/*.md` rather than inline Python strings, enabling controlled A/B evaluation across setups.

## Planned Package Layout

```text
src/ci_doctor/
  config.py          # pydantic-settings configuration (secrets from env only)
  schemas.py         # Diagnosis, ProposedEdit, CostRecord, RunResult
  cli.py             # Typer CLI entrypoint
  llm/               # LLMClient protocol, AnthropicClient, FakeLLM
  agent/             # Core diagnosis loop + scope router (in-niche vs out-of-scope)
  prompts/           # v1_baseline.md, v2_structured.md, v3_specialist.md
  tools/             # Tool protocol, ToolRegistry, get_logs, read_file, search_failures
  rag/               # Retriever protocol, Chroma store, ingestion, embeddings
  sources/           # LogSource protocol, local/GitHub log fetchers
  mcp_server/        # MCP server exposing the same ToolRegistry tools
  safety/            # Guards (allowlist, traversal, budgets) and log redaction
  cost/              # Per-run token, tool-call, latency, and dollar tracker
  publish/           # PRPublisher protocol and GitHub comment/PR publisher
```
