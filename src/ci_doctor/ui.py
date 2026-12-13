"""Interactive local web dashboard for CI Doctor (zero external dependencies)."""

from __future__ import annotations

import json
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
from ci_doctor.llm.base import LLMClient
from ci_doctor.publish.github_pr import format_diagnosis_comment
from ci_doctor.rag.ingest import ingest_cases
from ci_doctor.rag.store import InMemoryRetriever
from ci_doctor.safety.redact import redact_logs
from ci_doctor.sources.base import RunLogs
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


def diagnose_from_ui_payload(
    payload: dict[str, object],
    *,
    cases_dir: Path = CASES_DIR,
    repo_dir: Path = VICTIM_REPO_DIR,
    llm: LLMClient | None = None,
) -> dict[str, object]:
    """Execute DiagnoseAgent for a UI request using offline FakeLLM by default."""
    setup_key = str(payload.get("setup_key", "C"))
    raw_log = str(payload.get("raw_log", ""))
    setups = load_setups()
    setup: SetupConfig = setups.get(setup_key, setups["C"])

    redacted = redact_logs(raw_log)
    settings: Settings = load_settings()
    if not settings.model:
        settings = settings.model_copy(update={"model": "ui-offline-model"})

    registry: ToolRegistry | None = None
    if setup.use_tools:
        registry = ToolRegistry()
        registry.register(ReadFileTool(repo_dir))
        registry.register(CheckPythonVersionTool(repo_dir))
        if setup.use_rag:
            retriever = InMemoryRetriever()
            ingest_cases(cases_dir, retriever)
            registry.register(SearchFailuresTool(retriever))

    resolved_llm = llm if llm is not None else make_offline_fake_llm_for_setup(setup)
    router = ScopeRouter() if setup.use_router else None

    agent = DiagnoseAgent(
        llm=resolved_llm,
        settings=settings,
        prompt_name=setup.prompt,
        tools=registry,
        router=router,
    )
    run_id = f"ui-{uuid.uuid4().hex[:8]}"
    result = agent.diagnose(RunLogs(run_id=run_id, raw_log=raw_log))
    return {
        "redacted_count": redacted.total_redacted,
        "result": json.loads(result.model_dump_json()),
        "comment_markdown": format_diagnosis_comment(result),
    }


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
            else:
                self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            if self.path != "/api/diagnose":
                self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            payload = json.loads(raw)
            response = diagnose_from_ui_payload(
                payload if isinstance(payload, dict) else {},
                cases_dir=cases_dir,
                repo_dir=repo_dir,
            )
            self._send_json(response)

    return ThreadingHTTPServer((host, port), _Handler)


def launch_ui(*, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    """Start the local web UI server and optionally open the browser."""
    server = create_ui_server(host=host, port=port)
    url = f"http://{host}:{port}"
    print(f"CI Doctor UI running at {url} (Press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
