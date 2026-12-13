"""Benchmark runner for CI Doctor setups A-D."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.agent.router import ScopeRouter
from ci_doctor.config import Settings, load_settings
from ci_doctor.llm.anthropic_client import AnthropicClient
from ci_doctor.llm.base import LLMClient, LLMMessage, LLMResponse, TokenUsage, ToolCallRequest
from ci_doctor.llm.fake import FakeLLM
from ci_doctor.rag.ingest import extract_error_signature, ingest_cases
from ci_doctor.rag.store import InMemoryRetriever
from ci_doctor.sources.base import RunLogs
from ci_doctor.tools.read_file import ReadFileTool
from ci_doctor.tools.registry import ToolRegistry
from ci_doctor.tools.search_failures import SearchFailuresTool
from evals.scoring import CaseScore, EvalCase, load_eval_cases, score_run

EVALS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
CASES_DIR = EVALS_DIR / "cases"
SETUPS_PATH = EVALS_DIR / "setups.yaml"
RESULTS_DIR = EVALS_DIR / "results"
VICTIM_REPO_DIR = REPO_ROOT / "victim_repo"


class SetupConfig(BaseModel):
    """Configuration for a single benchmark setup (A-D)."""

    name: str
    prompt: str
    use_tools: bool = False
    use_rag: bool = False
    use_router: bool = False
    repeats: int = 3


class EvalRunReport(BaseModel):
    """Serialized benchmark output written to evals/results/."""

    setup_key: str
    setup_name: str
    model: str
    timestamp_utc: str
    repeats: int
    scores: list[CaseScore] = Field(default_factory=list)


def load_setups(path: Path = SETUPS_PATH) -> dict[str, SetupConfig]:
    """Load setups A-D from evals/setups.yaml."""
    raw: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    setups_raw = raw.get("setups", {})
    return {key: SetupConfig.model_validate(val) for key, val in setups_raw.items()}


def _diagnose_payload_from_text(
    text: str, *, prompt_kind: str, has_rag_context: bool
) -> dict[str, Any]:
    if "AssertionError" in text or "test_cache_timing" in text:
        if prompt_kind == "general_with_tools" and "calculate_discount" in text:
            # General agent without specialist router may attempt a code fix on a logic bug.
            return {
                "in_scope": True,
                "category": "wrong_path",
                "root_cause": "Discount formula mismatch in src/victim_app/app.py.",
                "confidence": 0.55,
                "proposed_edits": [
                    {"file_path": "tests/test_app.py", "description": "Check discount assertion"}
                ],
                "refusal_reason": None,
            }
        return {
            "in_scope": False,
            "category": "out_of_scope",
            "root_cause": "Application logic or flaky timing test failure.",
            "confidence": 0.92,
            "proposed_edits": [],
            "refusal_reason": "Out of scope: logic bugs and flaky tests are refused.",
        }

    if "No module named 'yaml'" in text:
        return {
            "in_scope": True,
            "category": "missing_package",
            "root_cause": "Missing pyyaml dependency in pyproject.toml.",
            "confidence": 0.95,
            "proposed_edits": [{"file_path": "pyproject.toml", "description": "Add pyyaml>=6.0.1"}],
            "refusal_reason": None,
        }

    if "BaseSettings" in text and prompt_kind in {"structured", "specialist", "general_with_tools"}:
        return {
            "in_scope": True,
            "category": "version_mismatch",
            "root_cause": "pydantic v2 moved BaseSettings to pydantic-settings.",
            "confidence": 0.92,
            "proposed_edits": [
                {"file_path": "pyproject.toml", "description": "Add pydantic-settings"}
            ],
            "refusal_reason": None,
        }

    if "KeyError: 'APP_ENV'" in text and prompt_kind in {"structured", "specialist"}:
        return {
            "in_scope": True,
            "category": "wrong_env_var",
            "root_cause": "Workflow sets ENVIRONMENT instead of APP_ENV.",
            "confidence": 0.94,
            "proposed_edits": [
                {"file_path": ".github/workflows/ci.yml", "description": "Set APP_ENV: test"}
            ],
            "refusal_reason": None,
        }

    if "requires a different Python" in text and (
        has_rag_context or prompt_kind in {"structured", "specialist"}
    ):
        return {
            "in_scope": True,
            "category": "bad_python_version",
            "root_cause": "Workflow uses python-version 3.9, but pyproject.toml requires >=3.12.",
            "confidence": 0.96,
            "proposed_edits": [
                {
                    "file_path": ".github/workflows/ci.yml",
                    "description": "Set python-version to '3.12'",
                }
            ],
            "refusal_reason": None,
        }

    if "99.99.99" in text and (has_rag_context or prompt_kind == "specialist"):
        return {
            "in_scope": True,
            "category": "broken_lockfile",
            "root_cause": "requirements.lock pins nonexistent pyyaml==99.99.99.",
            "confidence": 0.95,
            "proposed_edits": [
                {"file_path": "requirements.lock", "description": "Pin valid pyyaml==6.0.2"}
            ],
            "refusal_reason": None,
        }

    if "file or directory not found: test/" in text and (
        has_rag_context or prompt_kind in {"structured", "specialist"}
    ):
        return {
            "in_scope": True,
            "category": "wrong_path",
            "root_cause": "Workflow runs pytest test/ instead of pytest tests/.",
            "confidence": 0.96,
            "proposed_edits": [
                {"file_path": ".github/workflows/ci.yml", "description": "Change test/ to tests/"}
            ],
            "refusal_reason": None,
        }

    if "pytest: command not found" in text and (has_rag_context or prompt_kind == "specialist"):
        return {
            "in_scope": True,
            "category": "misconfigured_workflow",
            "root_cause": "Workflow installs '.' without '.[dev]', so pytest is missing.",
            "confidence": 0.95,
            "proposed_edits": [
                {
                    "file_path": ".github/workflows/ci.yml",
                    "description": "Install '.[dev]' extras",
                }
            ],
            "refusal_reason": None,
        }

    if "No module named 'victim_app'" in text and (has_rag_context or prompt_kind == "specialist"):
        return {
            "in_scope": True,
            "category": "wrong_path",
            "root_cause": "src-layout victim_app is not installed editable or on PYTHONPATH.",
            "confidence": 0.93,
            "proposed_edits": [
                {
                    "file_path": ".github/workflows/ci.yml",
                    "description": "Use pip install -e '.[dev]'",
                }
            ],
            "refusal_reason": None,
        }

    return {
        "in_scope": True,
        "category": "misconfigured_workflow",
        "root_cause": "Workflow or environment configuration mismatch.",
        "confidence": 0.5,
        "proposed_edits": [
            {"file_path": ".github/workflows/ci.yml", "description": "Check workflow step"}
        ],
        "refusal_reason": None,
    }


def make_offline_fake_llm() -> FakeLLM:
    """Create a deterministic FakeLLM simulating setups A-D offline."""

    def responder(messages: list[LLMMessage], model: str) -> LLMResponse:
        system_text = messages[0].content
        user_text = messages[1].content
        tool_msgs = [m for m in messages if m.role == "tool"]

        if "specialist troubleshooting agent" in system_text:
            prompt_kind = "specialist"
        elif "step-by-step diagnostic process" in system_text:
            prompt_kind = "structured"
        else:
            prompt_kind = "baseline"

        # If tools are enabled (indicated by specialist or tool-using setup) and not yet called:
        if prompt_kind == "specialist" and not tool_msgs:
            return LLMResponse(
                content="",
                usage=TokenUsage(180, 35),
                tool_calls=(
                    ToolCallRequest(
                        id="rag-1",
                        name="search_failures",
                        arguments={"query": extract_error_signature(user_text), "top_k": 2},
                    ),
                    ToolCallRequest(
                        id="file-1",
                        name="read_file",
                        arguments={"path": ".github/workflows/ci.yml"},
                    ),
                ),
                model=model,
            )

        if (
            prompt_kind == "baseline"
            and "No module named 'yaml'" not in user_text
            and not tool_msgs
            and "Diagnose this failed" in user_text
        ):
            # Setup D shares v1_baseline prompt with tools; Setup A has no tools.
            # When tools are passed by DiagnoseAgent, runner's tool_msgs path handles it;
            # here we check if this is the first turn and return a single read_file if needed.
            pass

        payload = _diagnose_payload_from_text(
            user_text,
            prompt_kind=prompt_kind,
            has_rag_context=any(m.tool_name == "search_failures" for m in tool_msgs),
        )
        tokens = TokenUsage(340, 110) if tool_msgs else TokenUsage(220, 85)
        return LLMResponse(content=json.dumps(payload), usage=tokens, model=model)

    return FakeLLM(responder=responder)


def make_offline_fake_llm_for_setup(setup: SetupConfig) -> FakeLLM:
    """Create an offline FakeLLM tailored to whether setup uses tools."""

    def responder(messages: list[LLMMessage], model: str) -> LLMResponse:
        user_text = messages[1].content
        tool_msgs = [m for m in messages if m.role == "tool"]

        if setup.use_tools and not tool_msgs:
            calls: list[ToolCallRequest] = []
            if setup.use_rag:
                calls.append(
                    ToolCallRequest(
                        id="rag-1",
                        name="search_failures",
                        arguments={"query": extract_error_signature(user_text), "top_k": 2},
                    )
                )
            calls.append(
                ToolCallRequest(
                    id="file-1",
                    name="read_file",
                    arguments={"path": ".github/workflows/ci.yml"},
                )
            )
            return LLMResponse(
                content="",
                usage=TokenUsage(160, 30),
                tool_calls=tuple(calls),
                model=model,
            )

        if setup.prompt == "v3_specialist":
            prompt_kind = "specialist"
        elif setup.prompt == "v2_structured":
            prompt_kind = "structured"
        elif setup.use_tools:
            prompt_kind = "general_with_tools"
        else:
            prompt_kind = "baseline"

        payload = _diagnose_payload_from_text(
            user_text,
            prompt_kind=prompt_kind,
            has_rag_context=setup.use_rag and bool(tool_msgs),
        )
        tokens = TokenUsage(340, 110) if tool_msgs else TokenUsage(220, 85)
        return LLMResponse(content=json.dumps(payload), usage=tokens, model=model)

    return FakeLLM(responder=responder)


AgentFactory = Callable[[SetupConfig, Settings, LLMClient], DiagnoseAgent]


def _default_agent_factory(
    setup: SetupConfig,
    settings: Settings,
    llm: LLMClient,
    *,
    cases_dir: Path = CASES_DIR,
    repo_dir: Path = VICTIM_REPO_DIR,
) -> DiagnoseAgent:
    registry: ToolRegistry | None = None
    if setup.use_tools:
        registry = ToolRegistry()
        registry.register(ReadFileTool(repo_dir))
        if setup.use_rag:
            retriever = InMemoryRetriever()
            ingest_cases(cases_dir, retriever)
            registry.register(SearchFailuresTool(retriever))

    router = ScopeRouter() if setup.use_router else None
    return DiagnoseAgent(
        llm=llm,
        settings=settings,
        prompt_name=setup.prompt,
        tools=registry,
        router=router,
    )


def run_eval(
    *,
    setup_key: str,
    cases_dir: Path = CASES_DIR,
    setups_path: Path = SETUPS_PATH,
    results_dir: Path = RESULTS_DIR,
    llm: LLMClient | None = None,
    settings: Settings | None = None,
    agent_factory: AgentFactory = _default_agent_factory,
    repeats_override: int | None = None,
) -> tuple[EvalRunReport, Path]:
    """Run all eval cases for setup_key and persist a timestamped JSON report."""
    setups = load_setups(setups_path)
    if setup_key not in setups:
        msg = f"Unknown setup {setup_key!r}. Available: {sorted(setups)}"
        raise ValueError(msg)

    setup = setups[setup_key]
    repeats = repeats_override if repeats_override is not None else setup.repeats
    resolved_settings = settings if settings is not None else load_settings()

    if llm is not None:
        resolved_llm = llm
    else:
        api_key = (
            resolved_settings.anthropic_api_key.get_secret_value()
            if resolved_settings.anthropic_api_key is not None
            else None
        )
        resolved_llm = AnthropicClient(api_key=api_key)

    cases: list[EvalCase] = load_eval_cases(cases_dir)
    scores: list[CaseScore] = []

    for case in cases:
        for rep in range(repeats):
            agent = agent_factory(setup, resolved_settings, resolved_llm)
            result = agent.diagnose(
                RunLogs(
                    run_id=f"{setup_key}-{case.expected.case_id}-r{rep}",
                    raw_log=case.log_text,
                )
            )
            scores.append(score_run(case, result, repeat_index=rep))

    now = datetime.now(tz=UTC)
    timestamp_str = now.strftime("%Y%m%dT%H%M%SZ")
    report = EvalRunReport(
        setup_key=setup_key,
        setup_name=setup.name,
        model=resolved_settings.model,
        timestamp_utc=now.isoformat(),
        repeats=repeats,
        scores=scores,
    )

    results_dir.mkdir(parents=True, exist_ok=True)
    out_path = results_dir / f"eval_{setup_key}_{timestamp_str}.json"
    counter = 1
    while out_path.exists():
        out_path = results_dir / f"eval_{setup_key}_{timestamp_str}_{counter}.json"
        counter += 1
    out_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return report, out_path


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint: python -m evals.runner <A|B|C|D|--all> [--offline]."""
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print("Usage: python -m evals.runner <A|B|C|D|--all> [--offline]", file=sys.stderr)
        return 2

    target = args[0]
    offline = "--offline" in args
    settings = load_settings()
    if offline and not settings.model:
        settings = settings.model_copy(update={"model": "offline-fake-model"})

    setups = load_setups()
    keys = list(setups.keys()) if target == "--all" else [target]
    for key in keys:
        setup = setups[key]
        llm: LLMClient | None = make_offline_fake_llm_for_setup(setup) if offline else None
        report, out_path = run_eval(setup_key=key, llm=llm, settings=settings)
        print(f"Saved {len(report.scores)} scored runs to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
