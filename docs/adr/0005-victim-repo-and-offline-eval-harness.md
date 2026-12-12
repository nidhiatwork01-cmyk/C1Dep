# ADR 0005: Victim Repo Bug Layout and Offline Eval Harness

## Context
CI Doctor benchmarks 10 distinct failure modes (8 in-niche Python dependency/environment/config failures and 2 out-of-scope logic/flaky-test failures) across multiple agent setups with 3 repeats per case. Storing 10 nested `.git` branches directly inside the parent repository would introduce submodule/gitlink complexity.

## Decision
`victim_repo/` holds the clean, passing Python 3.12 application and tests, paired with `victim_repo/setup_branches.py` to materialize a 10-branch git repository on demand. The benchmark harness (`evals/cases/`, `evals/scoring.py`, `evals/runner.py`, `evals/report.py`) stores each case's failing log and `expected.json` ground truth, persists immutable timestamped JSON results under `evals/results/`, and reads manual Copilot scores from `evals/manual/copilot_results.json`.

## Consequences
All 10 benchmark cases are version-controlled, inspectable, and runnable offline with `FakeLLM` or live with `AnthropicClient`, without nested `.git` conflicts.
