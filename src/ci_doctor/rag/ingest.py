"""Ingest past CI failure cases into a Retriever store."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from ci_doctor.rag.base import FailureRecord


class FailureStore(Protocol):
    """Minimal write interface implemented by InMemoryRetriever and ChromaRetriever."""

    def add(self, records: list[FailureRecord]) -> int:
        """Index FailureRecord items and return count added."""
        ...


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
        log_snippet = log_path.read_text(encoding="utf-8").strip()[:400]
        expected_files = ", ".join(data.get("expected_files", []))
        records.append(
            FailureRecord(
                case_id=str(data["case_id"]),
                category=str(data["category"]),
                summary=log_snippet,
                root_cause=str(data.get("description", "")),
                fix_summary=f"Inspect/update: {expected_files}" if expected_files else "Refuse",
            )
        )
    return records


def ingest_cases(cases_dir: Path, store: FailureStore) -> int:
    """Load failure cases from cases_dir and index them into store."""
    records = load_records_from_cases_dir(cases_dir)
    return store.add(records)
