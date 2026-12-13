"""In-memory and Chroma-backed Retriever implementations."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ci_doctor.rag.base import FailureRecord
from ci_doctor.rag.embeddings import Embedder, HashEmbedder, cosine_similarity


class InMemoryRetriever:
    """Offline Retriever backed by an Embedder and in-memory vectors."""

    def __init__(self, *, embedder: Embedder | None = None) -> None:
        self._embedder: Embedder = embedder if embedder is not None else HashEmbedder()
        self._items: list[tuple[FailureRecord, list[float]]] = []

    def add(self, records: Iterable[FailureRecord]) -> int:
        """Index FailureRecord items and return the number added."""
        count = 0
        for rec in records:
            text = f"{rec.category} {rec.summary} {rec.root_cause} {rec.fix_summary}"
            vec = self._embedder.embed(text)
            self._items.append((rec, vec))
            count += 1
        return count

    def search(self, query: str, *, top_k: int = 3, min_score: float = 0.0) -> list[FailureRecord]:
        """Return up to top_k most similar FailureRecords with score >= min_score."""
        if top_k <= 0 or not self._items:
            return []

        query_vec = self._embedder.embed(query)
        scored: list[tuple[float, FailureRecord]] = []
        for rec, vec in self._items:
            score = cosine_similarity(query_vec, vec)
            if score < min_score:
                continue
            scored.append(
                (
                    score,
                    FailureRecord(
                        case_id=rec.case_id,
                        category=rec.category,
                        summary=rec.summary,
                        root_cause=rec.root_cause,
                        fix_summary=rec.fix_summary,
                        score=round(score, 4),
                        metadata=dict(rec.metadata),
                    ),
                )
            )
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [rec for _, rec in scored[:top_k]]


class ChromaRetriever:
    """Retriever backed by a ChromaDB collection (optional [rag] extra)."""

    def __init__(
        self,
        *,
        collection_name: str = "ci_doctor_failures",
        persist_directory: str | None = None,
        collection: Any | None = None,
    ) -> None:
        if collection is not None:
            self._collection = collection
            return

        try:
            import chromadb
        except ImportError as exc:
            msg = "Install the 'rag' extra to use ChromaRetriever: pip install -e '.[rag]'"
            raise ImportError(msg) from exc

        client = (
            chromadb.PersistentClient(path=persist_directory)
            if persist_directory
            else chromadb.Client()
        )
        self._collection = client.get_or_create_collection(name=collection_name)

    def add(self, records: Iterable[FailureRecord]) -> int:
        """Upsert FailureRecord items into the Chroma collection."""
        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, str]] = []
        for rec in records:
            ids.append(rec.case_id)
            documents.append(f"{rec.category}: {rec.summary}\n{rec.root_cause}")
            metadatas.append(
                {
                    "case_id": rec.case_id,
                    "category": rec.category,
                    "summary": rec.summary,
                    "root_cause": rec.root_cause,
                    "fix_summary": rec.fix_summary,
                }
            )
        if not ids:
            return 0
        self._collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
        return len(ids)

    def search(self, query: str, *, top_k: int = 3, min_score: float = 0.0) -> list[FailureRecord]:
        """Query ChromaDB for top_k similar past failures with score >= min_score."""
        if top_k <= 0:
            return []
        raw = self._collection.query(query_texts=[query], n_results=top_k)
        metadatas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        results: list[FailureRecord] = []
        for idx, meta in enumerate(metadatas):
            dist = float(distances[idx]) if idx < len(distances) else 1.0
            similarity = round(max(0.0, 1.0 - dist), 4)
            if similarity < min_score:
                continue
            results.append(
                FailureRecord(
                    case_id=str(meta.get("case_id", "")),
                    category=str(meta.get("category", "")),
                    summary=str(meta.get("summary", "")),
                    root_cause=str(meta.get("root_cause", "")),
                    fix_summary=str(meta.get("fix_summary", "")),
                    score=similarity,
                )
            )
        return results
