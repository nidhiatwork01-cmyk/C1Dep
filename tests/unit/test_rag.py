"""Unit tests for offline RAG embeddings, stores, and case ingestion."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ci_doctor.rag.base import FailureRecord, Retriever
from ci_doctor.rag.embeddings import HashEmbedder, cosine_similarity
from ci_doctor.rag.ingest import ingest_cases
from ci_doctor.rag.store import ChromaRetriever, InMemoryRetriever


@pytest.mark.unit
def test_hash_embedder_is_deterministic_and_unit_normalized() -> None:
    embedder = HashEmbedder(dimensions=64)
    v1 = embedder.embed("ModuleNotFoundError: No module named 'yaml'")
    v2 = embedder.embed("ModuleNotFoundError: No module named 'yaml'")
    v3 = embedder.embed("KeyError: 'APP_ENV' in workflow")

    assert len(v1) == 64
    assert v1 == v2
    assert cosine_similarity(v1, v2) == pytest.approx(1.0)
    assert cosine_similarity(v1, v3) < 0.9


@pytest.mark.unit
def test_in_memory_retriever_and_ingest_cases() -> None:
    retriever = InMemoryRetriever()
    assert isinstance(retriever, Retriever)

    cases_dir = Path(__file__).resolve().parents[2] / "evals" / "cases"
    added = ingest_cases(cases_dir, retriever)
    assert added == 10

    hits = retriever.search("ModuleNotFoundError: No module named 'yaml'", top_k=3)
    assert len(hits) == 3
    assert hits[0].case_id == "case_01_missing_package"
    assert hits[0].score > 0.0


@pytest.mark.unit
def test_chroma_retriever_with_injected_collection() -> None:
    class _StubCollection:
        def __init__(self) -> None:
            self.upserted_ids: list[str] = []

        def upsert(
            self,
            *,
            ids: list[str],
            documents: list[str],
            metadatas: list[dict[str, str]],
        ) -> None:
            self.upserted_ids.extend(ids)

        def query(self, *, query_texts: list[str], n_results: int) -> dict[str, Any]:
            return {
                "metadatas": [
                    [
                        {
                            "case_id": "c1",
                            "category": "missing_package",
                            "summary": "No module named yaml",
                            "root_cause": "Missing pyyaml",
                            "fix_summary": "Add pyyaml",
                        }
                    ]
                ],
                "distances": [[0.15]],
            }

    stub = _StubCollection()
    retriever = ChromaRetriever(collection=stub)
    assert isinstance(retriever, Retriever)

    count = retriever.add(
        [
            FailureRecord(
                case_id="c1",
                category="missing_package",
                summary="No module named yaml",
                root_cause="Missing pyyaml",
                fix_summary="Add pyyaml",
            )
        ]
    )
    assert count == 1
    assert stub.upserted_ids == ["c1"]

    results = retriever.search("yaml missing", top_k=1)
    assert len(results) == 1
    assert results[0].case_id == "c1"
    assert results[0].score == pytest.approx(0.85)
