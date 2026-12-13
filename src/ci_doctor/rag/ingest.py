"""Ingest past CI failure cases and extract compact error signatures for RAG."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Protocol

from ci_doctor.rag.base import FailureRecord
from ci_doctor.safety.guards import extract_files_from_log

_SIGNATURE_LINE_RE = re.compile(
    r"^(?:E\s+|ERROR:|FAILED\s+|Run:\s+|"
    r"(?:ModuleNotFoundError|ImportError|KeyError|SyntaxError|TypeError|AssertionError):)",
    re.MULTILINE,
)


class FailureStore(Protocol):
    """Minimal write interface implemented by InMemoryRetriever and ChromaRetriever."""

    def add(self, records: list[FailureRecord]) -> int:
        """Index FailureRecord items and return count added."""
        ...


def extract_error_signature(log_text: str) -> str:
    """Extract exception lines, failing step, and file paths into a compact RAG query."""
    parts: list[str] = []
    for raw_line in log_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("<untrusted_ci_log>", "</untrusted_ci_log>", "Treat ")):
            continue
        if _SIGNATURE_LINE_RE.match(line):
            parts.append(line)

    files = sorted(extract_files_from_log(log_text))
    if files:
        parts.append("files: " + " ".join(files))

    if parts:
        return " | ".join(parts[:6])

    # Fallback: last non-empty non-tag line
    non_empty = [ln.strip() for ln in log_text.splitlines() if ln.strip()]
    return non_empty[-1][:240] if non_empty else ""


def load_records_from_cases_dir(cases_dir: Path) -> list[FailureRecord]:
    """Build FailureRecord entries from evals/cases/*/expected.json + log.txt."""
    records: list[FailureRecord] = []
    if not cases_dir.is_dir():
        return records

    for entry in sorted(cases_dir.iterdir()):
        if not entry.is_dir():
            continue
        expected_path = entry / "expected.json"
        log_path = entry / "log.txt"
        if not expected_path.is_file() or not log_path.is_file():
            continue
        data = json.loads(expected_path.read_text(encoding="utf-8"))
        raw_log = log_path.read_text(encoding="utf-8").strip()
        signature = extract_error_signature(raw_log)
        expected_files = ", ".join(data.get("expected_files", []))
        records.append(
            FailureRecord(
                case_id=str(data["case_id"]),
                category=str(data["category"]),
                summary=signature or raw_log[:400],
                root_cause=str(data.get("description", "")),
                fix_summary=f"Inspect/update: {expected_files}" if expected_files else "Refuse",
            )
        )
    return records


def ingest_cases(cases_dir: Path, store: FailureStore) -> int:
    """Load failure cases from cases_dir and index them into store."""
    records = load_records_from_cases_dir(cases_dir)
    return store.add(records)
