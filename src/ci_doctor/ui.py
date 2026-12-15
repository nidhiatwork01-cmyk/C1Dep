"""Interactive AI Agent web workspace for CI Doctor (zero external dependencies)."""

from __future__ import annotations

import json
import os
import sys
import threading
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ci_doctor.agent.core import DiagnoseAgent
from ci_doctor.agent.router import ScopeRouter
from ci_doctor.config import Settings, load_settings
from ci_doctor.llm.anthropic_client import AnthropicClient
from ci_doctor.llm.base import LLMClient
from ci_doctor.llm.groq_client import GroqClient
from ci_doctor.publish.github_pr import format_diagnosis_comment
from ci_doctor.rag.ingest import ingest_cases
from ci_doctor.rag.store import InMemoryRetriever
from ci_doctor.safety.redact import redact_logs
from ci_doctor.sources.base import RunLogs
from ci_doctor.tools.base import Tool, ToolResult
from ci_doctor.tools.check_python_version import CheckPythonVersionTool
from ci_doctor.tools.read_file import ReadFileTool
from ci_doctor.tools.registry import ToolRegistry
from ci_doctor.tools.search_failures import SearchFailuresTool

_REPO_ROOT = Path(__file__).resolve().parents[2]
if (_REPO_ROOT / "evals").is_dir() and str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from evals.report import SummaryRow, load_copilot_row, summarize_report  # noqa: E402
from evals.runner import (  # noqa: E402
    CASES_DIR,
    RESULTS_DIR,
    VICTIM_REPO_DIR,
    EvalRunReport,
    SetupConfig,
    load_setups,
    make_offline_fake_llm_for_setup,
)
from evals.scoring import load_eval_cases  # noqa: E402

_UI_HTML_PATH = Path(__file__).resolve().with_name("ui.html")


class _TracingTool:
    """Wrapper around a Tool that records its arguments and output for the UI timeline."""

    def __init__(self, inner: Tool, trace: list[dict[str, object]]) -> None:
        self._inner = inner
        self._trace = trace

    @property
    def name(self) -> str:
        return self._inner.name

    @property
    def description(self) -> str:
        return self._inner.description

    @property
    def input_schema(self) -> dict[str, object]:
        return self._inner.input_schema

    def run(self, arguments: dict[str, object]) -> ToolResult:
        result = self._inner.run(arguments)
        self._trace.append(
            {
                "kind": "tool_call",
                "title": f"Tool: {self._inner.name}",
                "detail": f"args={json.dumps(arguments)}",
                "output": result.output[:600],
                "is_error": result.is_error,
            }
        )
        return result


def build_ui_html() -> str:
    """Return the self-contained HTML dashboard."""
    return _UI_HTML_PATH.read_text(encoding="utf-8")


def get_cases_payload(cases_dir: Path = CASES_DIR) -> list[dict[str, object]]:
    """Return eval cases formatted for the UI dropdown."""
    return [
        {
            "case_id": c.expected.case_id,
            "in_scope": c.expected.in_scope,
            "category": c.expected.category,
            "description": c.expected.description,
            "log_text": c.log_text,
        }
        for c in load_eval_cases(cases_dir)
    ]


def get_benchmark_payload(results_dir: Path = RESULTS_DIR) -> list[dict[str, object]]:
    """Load the latest result per setup plus the manual Copilot row."""
    latest_by_setup: dict[str, Path] = {}
    if results_dir.is_dir():
        for path in sorted(results_dir.glob("eval_*.json")):
            parts = path.stem.split("_")
            if len(parts) >= 2:
                latest_by_setup[parts[1]] = path

    rows: list[SummaryRow] = []
    for key in sorted(latest_by_setup):
        report = EvalRunReport.model_validate_json(latest_by_setup[key].read_text(encoding="utf-8"))
        rows.append(summarize_report(report))

    copilot = load_copilot_row()
    if copilot is not None:
        rows.append(copilot)

    return [
        {
            "setup": r.setup,
            "root_cause_accuracy": r.root_cause_accuracy,
            "fix_pass_rate": r.fix_pass_rate,
            "refusal_accuracy": r.refusal_accuracy,
            "avg_tool_calls": r.avg_tool_calls,
            "avg_tokens": r.avg_tokens,
            "total_dollars": r.total_dollars,
        }
        for r in rows
    ]


def resolve_ui_llm(
    settings: Settings,
    setup: SetupConfig,
    *,
    use_live: bool = False,
    injected_llm: LLMClient | None = None,
) -> tuple[LLMClient, str]:
    """Return (LLMClient, human-readable backend label) for the UI."""
    if injected_llm is not None:
        return injected_llm, type(injected_llm).__name__

    if use_live and settings.model.strip():
        if settings.anthropic_api_key is not None:
            return (
                AnthropicClient(api_key=settings.anthropic_api_key.get_secret_value()),
                f"AnthropicClient ({settings.model})",
            )
        if settings.groq_api_key is not None:
            return (
                GroqClient(api_key=settings.groq_api_key.get_secret_value()),
                f"GroqClient ({settings.model})",
            )
    return make_offline_fake_llm_for_setup(setup), "FakeLLM (offline)"


def get_status_payload() -> dict[str, object]:
    """Return whether a live LLMClient (Anthropic or Groq) is configured or FakeLLM is active."""
    settings = load_settings()
    has_model = bool(settings.model.strip())
    if has_model and settings.anthropic_api_key is not None:
        return {"live_available": True, "llm_backend": f"AnthropicClient ({settings.model})"}
    if has_model and settings.groq_api_key is not None:
        return {"live_available": True, "llm_backend": f"GroqClient ({settings.model})"}
    return {"live_available": False, "llm_backend": "FakeLLM (offline)"}


def diagnose_from_ui_payload(
    payload: dict[str, object],
    *,
    cases_dir: Path = CASES_DIR,
    repo_dir: Path = VICTIM_REPO_DIR,
    llm: LLMClient | None = None,
) -> dict[str, object]:
    """Execute DiagnoseAgent and return diagnosis + step-by-step agent trace."""
    setup_key = str(payload.get("setup_key", "C"))
    raw_log = str(payload.get("raw_log", ""))
    use_live = bool(payload.get("use_live", False))
    setups = load_setups()
    setup: SetupConfig = setups.get(setup_key, setups["C"])

    trace: list[dict[str, object]] = []
    redacted = redact_logs(raw_log)
    trace.append(
        {
            "kind": "safety",
            "title": "Secret & PII Redaction",
            "detail": (
                f"Redacted {redacted.total_redacted} sensitive item(s) before LLM call."
                if redacted.total_redacted
                else "No secrets or emails found in log."
            ),
            "output": "",
            "is_error": False,
        }
    )

    router = ScopeRouter() if setup.use_router else None
    if router is not None:
        decision = router.classify(redacted.text)
        trace.append(
            {
                "kind": "router",
                "title": "Scope Router Classification",
                "detail": (f"in_scope={decision.in_scope} — {decision.reason}"),
                "output": "",
                "is_error": not decision.in_scope,
            }
        )

    settings: Settings = load_settings()
    if not settings.model:
        settings = settings.model_copy(update={"model": "ui-offline-model"})

    registry: ToolRegistry | None = None
    if setup.use_tools:
        registry = ToolRegistry()
        registry.register(_TracingTool(ReadFileTool(repo_dir), trace))
        registry.register(_TracingTool(CheckPythonVersionTool(repo_dir), trace))
        if setup.use_rag:
            retriever = InMemoryRetriever()
            ingest_cases(cases_dir, retriever)
            registry.register(_TracingTool(SearchFailuresTool(retriever), trace))

    resolved_llm, llm_backend = resolve_ui_llm(settings, setup, use_live=use_live, injected_llm=llm)
    agent = DiagnoseAgent(
        llm=resolved_llm,
        settings=settings,
        prompt_name=setup.prompt,
        tools=registry,
        router=router,
    )
    run_id = f"ui-{uuid.uuid4().hex[:8]}"
    result = agent.diagnose(RunLogs(run_id=run_id, raw_log=raw_log))

    trace.append(
        {
            "kind": "guardrail",
            "title": "Pydantic Validation & Edit Allowlist",
            "detail": (f"status={result.status} | rejected_edits={len(result.rejected_edits)}"),
            "output": "",
            "is_error": len(result.rejected_edits) > 0,
        }
    )

    return {
        "redacted_count": redacted.total_redacted,
        "llm_backend": llm_backend,
        "result": json.loads(result.model_dump_json()),
        "comment_markdown": format_diagnosis_comment(result),
        "trace": trace,
    }


def answer_followup_question(payload: dict[str, object]) -> dict[str, str]:
    """Answer a user follow-up question about the active diagnosis."""
    question = str(payload.get("question", "")).strip()
    raw_result = payload.get("result")
    result: dict[str, Any] = raw_result if isinstance(raw_result, dict) else {}
    raw_diag = result.get("diagnosis")
    diag: dict[str, Any] = raw_diag if isinstance(raw_diag, dict) else {}
    raw_cost = result.get("cost")
    cost: dict[str, Any] = raw_cost if isinstance(raw_cost, dict) else {}
    rejected = result.get("rejected_edits")
    rejected_list = rejected if isinstance(rejected, list) else []

    q_lower = question.lower()
    if not question:
        return {"answer": "Ask me anything about this diagnosis, its cost, or safety checks."}

    if "cost" in q_lower or "token" in q_lower or "dollar" in q_lower:
        return {
            "answer": (
                f"This run used {cost.get('total_tokens', 0)} tokens "
                f"({cost.get('input_tokens', 0)} in / {cost.get('output_tokens', 0)} out), "
                f"{cost.get('tool_calls', 0)} tool call(s), and cost "
                f"${float(cost.get('estimated_dollars', 0.0)):.4f}."
            )
        }

    if "refus" in q_lower or "scope" in q_lower:
        if diag.get("in_scope") is False:
            return {
                "answer": (
                    f"I refused this run because it is out of scope: "
                    f"{diag.get('refusal_reason', 'Not a Python env/dependency/config issue.')}"
                )
            }
        return {
            "answer": (
                f"This failure is in-scope under '{diag.get('category', 'unknown')}' "
                "because it is a Python dependency, environment, or workflow config issue."
            )
        }

    if "reject" in q_lower or "block" in q_lower or "safe" in q_lower or "inject" in q_lower:
        if rejected_list:
            files = ", ".join(str(item.get("file_path", "")) for item in rejected_list)
            return {
                "answer": (
                    f"The safety allowlist blocked edits to [{files}] because they did not "
                    "appear in the failing log or explicit allowlist."
                )
            }
        return {
            "answer": (
                "Logs were redacted before the LLM call, wrapped in <untrusted_ci_log>, "
                "and every proposed edit was checked against path-traversal and allowlist rules."
            )
        }

    edits = diag.get("proposed_edits")
    if isinstance(edits, list) and edits:
        first = edits[0] if isinstance(edits[0], dict) else {}
        return {
            "answer": (
                f"Root cause: {diag.get('root_cause', 'N/A')} "
                f"Recommended minimal edit in `{first.get('file_path', '')}`: "
                f"{first.get('description', '')}"
            )
        }

    return {"answer": f"Root cause: {diag.get('root_cause', result.get('status', 'N/A'))}"}


def create_ui_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    cases_dir: Path = CASES_DIR,
    repo_dir: Path = VICTIM_REPO_DIR,
    results_dir: Path = RESULTS_DIR,
) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer serving the CI Doctor web UI."""

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _send_json(self, data: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/":
                body = build_ui_html().encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/cases":
                self._send_json(get_cases_payload(cases_dir))
            elif self.path == "/api/benchmark":
                self._send_json(get_benchmark_payload(results_dir))
            elif self.path == "/api/status":
                self._send_json(get_status_payload())
            else:
                self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            payload = json.loads(raw)
            body = payload if isinstance(payload, dict) else {}

            try:
                if self.path == "/api/diagnose":
                    self._send_json(
                        diagnose_from_ui_payload(body, cases_dir=cases_dir, repo_dir=repo_dir)
                    )
                elif self.path == "/api/chat":
                    self._send_json(answer_followup_question(body))
                else:
                    self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            except Exception as exc:
                msg = str(exc)
                status = (
                    HTTPStatus.TOO_MANY_REQUESTS
                    if "429" in msg
                    else HTTPStatus.INTERNAL_SERVER_ERROR
                )
                self._send_json({"error": msg}, status=status)

    return ThreadingHTTPServer((host, port), _Handler)


def launch_ui(*, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    """Start the local web UI server and optionally open the browser."""
    env_port = os.environ.get("PORT")
    resolved_port = int(env_port) if env_port else port
    resolved_host = os.environ.get("HOST", "0.0.0.0" if env_port else host)
    server = create_ui_server(host=resolved_host, port=resolved_port)
    url = f"http://{resolved_host}:{resolved_port}"
    print(f"CI Doctor UI running at {url} (Press Ctrl+C to stop)")
    if open_browser and not env_port:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
