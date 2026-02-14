"""Vector search abstraction and implementations."""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """Vector search result."""

    doc_id: str
    score: float
    metadata: dict


class VectorSearchProvider(ABC):
    """Abstract vector search provider."""

    @abstractmethod
    async def search(
        self,
        query_vector: list[float],
        vectors: list[tuple[str, list[float]]],
        top_k: int = 10,
    ) -> list[SearchResult]:
        """Search for similar vectors.

        Args:
            query_vector: The query embedding.
            vectors: List of (doc_id, embedding) tuples to search through.
            top_k: Number of top results to return.

        Returns:
            List of SearchResult sorted by score descending.
        """
        ...


class InMemoryVectorSearch(VectorSearchProvider):
    """In-memory vector search using numpy cosine similarity.

    Suitable for local development and datasets up to ~10k records.
    For production scale, swap to MongoAtlasVectorSearch.
    """

    async def search(
        self,
        query_vector: list[float],
        vectors: list[tuple[str, list[float]]],
        top_k: int = 10,
    ) -> list[SearchResult]:
        """Cosine similarity search in memory."""
        if not vectors:
            return []

        query = np.array(query_vector, dtype=np.float32)
        query_norm = np.linalg.norm(query)
        if query_norm == 0:
            return []

        results: list[SearchResult] = []
        for doc_id, vec in vectors:
            v = np.array(vec, dtype=np.float32)
            v_norm = np.linalg.norm(v)
            if v_norm == 0:
                continue
            score = float(np.dot(query, v) / (query_norm * v_norm))
            results.append(SearchResult(doc_id=doc_id, score=score, metadata={}))

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]
