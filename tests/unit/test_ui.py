"""Unit tests for the interactive local web UI and API handlers."""

from __future__ import annotations

import json
import threading
import urllib.request

import pytest
from evals.runner import SetupConfig

from ci_doctor.config import Settings
from ci_doctor.ui import create_ui_server, resolve_ui_llm


@pytest.mark.unit
def test_ui_server_serves_html_cases_benchmark_and_diagnose() -> None:
    server = create_ui_server(host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/") as resp:
            html = resp.read().decode("utf-8")
            assert "CI Doctor" in html
            assert "Run CI Doctor Agent" in html

        with urllib.request.urlopen(f"{base}/api/cases") as resp:
            cases = json.loads(resp.read().decode("utf-8"))
            assert len(cases) == 10

        with urllib.request.urlopen(f"{base}/api/benchmark") as resp:
            bench = json.loads(resp.read().decode("utf-8"))
            assert len(bench) >= 1

        req = urllib.request.Request(
            f"{base}/api/diagnose",
            data=json.dumps(
                {
                    "setup_key": "C",
                    "raw_log": (
                        "GITHUB_TOKEN=ghp_1234567890abcdefghijklmnop\n"
                        "ModuleNotFoundError: No module named 'yaml' in pyproject.toml"
                    ),
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(f"{base}/api/status") as resp:
            status_data = json.loads(resp.read().decode("utf-8"))
            assert "llm_backend" in status_data

        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            assert data["redacted_count"] >= 1
            assert data["llm_backend"] == "FakeLLM (offline)"
            cost = data["result"]["cost"]
            assert cost["total_tokens"] == cost["input_tokens"] + cost["output_tokens"]
            assert data["result"]["status"] == "success"
            assert data["result"]["cost"]["tool_calls"] == 2
            assert "## CI Doctor Diagnosis" in data["comment_markdown"]
            assert len(data["trace"]) >= 4

        chat_req = urllib.request.Request(
            f"{base}/api/chat",
            data=json.dumps({"question": "What was the cost?", "result": data["result"]}).encode(
                "utf-8"
            ),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(chat_req) as resp:
            chat_data = json.loads(resp.read().decode("utf-8"))
            assert "tokens" in chat_data["answer"]
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.unit
def test_resolve_ui_llm_reports_fake_when_unconfigured() -> None:
    setup = SetupConfig(name="C", prompt="v3_specialist", use_tools=True, use_rag=True)
    _, label = resolve_ui_llm(Settings(model=""), setup, use_live=True)
    assert label == "FakeLLM (offline)"


@pytest.mark.unit
def test_resolve_ui_llm_selects_groq_when_groq_key_configured() -> None:
    from pydantic import SecretStr

    setup = SetupConfig(name="C", prompt="v3_specialist", use_tools=True, use_rag=True)
    settings = Settings(model="llama-3.3-70b-versatile", groq_api_key=SecretStr("gsk_test"))
    _, label = resolve_ui_llm(settings, setup, use_live=True)
    assert label == "GroqClient (llama-3.3-70b-versatile)"
