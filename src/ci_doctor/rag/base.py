"""Protocol and data types for failure-history retrieval."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class FailureRecord:
    """A past CI failure and its verified resolution."""

    case_id: str
    category: str
    summary: str
    root_cause: str
    fix_summary: str
    score: float = 0.0
    metadata: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class Retriever(Protocol):
    """Interface for retrieving similar past CI failures."""

    def search(self, query: str, *, top_k: int = 3, min_score: float = 0.0) -> list[FailureRecord]:
        """Return up to top_k past failures with similarity >= min_score."""
        ...
