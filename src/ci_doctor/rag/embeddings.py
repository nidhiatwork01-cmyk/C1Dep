"""Embedding interface and deterministic offline hash embedder."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol, runtime_checkable

_TOKEN_RE = re.compile(r"[a-z0-9_.-]+")


@runtime_checkable
class Embedder(Protocol):
    """Interface for converting text into a normalized float vector."""

    def embed(self, text: str) -> list[float]:
        """Return a fixed-length embedding vector for text."""
        ...


class HashEmbedder:
    """Deterministic, dependency-free feature-hashing embedder for offline RAG."""

    def __init__(self, dimensions: int = 128) -> None:
        if dimensions <= 0:
            msg = "dimensions must be positive."
            raise ValueError(msg)
        self._dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        """Hash lowercase tokens into a unit-normalized dense vector."""
        vec = [0.0] * self._dimensions
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec

        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dimensions
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return vec
        return [v / norm for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)
