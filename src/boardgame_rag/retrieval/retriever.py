"""Join vector search hits to canonical chunk text and metadata."""

from __future__ import annotations

from typing import Any

from ..config import (
    RETRIEVAL_BM25_B,
    RETRIEVAL_BM25_K1,
    RETRIEVAL_CANDIDATE_LIMIT,
    RETRIEVAL_RRF_K,
)
from ..embedding import EmbeddingRunner
from .chunk_store import ChunkStore
from .keyword_search import BM25Index
from .qdrant_store import QdrantStore


class Retriever:
    def __init__(
        self,
        *,
        embedder: EmbeddingRunner | None = None,
        vectors: QdrantStore | None = None,
        chunks: ChunkStore | None = None,
        candidate_limit: int = RETRIEVAL_CANDIDATE_LIMIT,
        rrf_k: int = RETRIEVAL_RRF_K,
    ) -> None:
        if candidate_limit < 1:
            raise ValueError("candidate_limit must be positive")
        if rrf_k < 1:
            raise ValueError("rrf_k must be positive")
        self.embedder = embedder or EmbeddingRunner()
        self.vectors = vectors or QdrantStore()
        self.chunks = chunks or ChunkStore()
        self.candidate_limit = candidate_limit
        self.rrf_k = rrf_k
        self._keyword_index: BM25Index | None = None

    def retrieve(
        self,
        translated_query: str,
        *,
        limit: int = 5,
        game_id: str | None = None,
        edition_id: str | None = None,
        expansion_id: str | None = None,
        keyword_query: str | None = None,
        dense_only: bool = False,
    ) -> list[dict[str, Any]]:
        query_vector = self.embedder.encode_query(translated_query)
        dense_hits = self.vectors.search(
            query_vector,
            limit=max(limit, self.candidate_limit),
            game_id=game_id,
            edition_id=edition_id,
            expansion_id=expansion_id,
        )
        if dense_only:
            hits = dense_hits[:limit]
            records = self.chunks.get_many([hit.chunk_id for hit in hits])
            for record, hit in zip(records, hits):
                record["retrieval_score"] = hit.score
                record["dense_score"] = hit.score
            return records

        if self._keyword_index is None:
            self._keyword_index = BM25Index(
                self.chunks.get_all(),
                k1=RETRIEVAL_BM25_K1,
                b=RETRIEVAL_BM25_B,
            )
        keyword_hits = self._keyword_index.search(
            " ".join(part for part in (keyword_query, translated_query) if part),
            limit=max(limit, self.candidate_limit),
            game_id=game_id,
            edition_id=edition_id,
            expansion_id=expansion_id,
        )

        fused: dict[str, dict[str, float]] = {}
        for rank, hit in enumerate(dense_hits, start=1):
            entry = fused.setdefault(hit.chunk_id, {"rrf": 0.0})
            entry["rrf"] += 1.0 / (self.rrf_k + rank)
            entry["dense_score"] = hit.score
            entry["dense_rank"] = float(rank)
        for rank, hit in enumerate(keyword_hits, start=1):
            entry = fused.setdefault(hit["chunk_id"], {"rrf": 0.0})
            entry["rrf"] += 1.0 / (self.rrf_k + rank)
            entry["keyword_score"] = hit["score"]
            entry["keyword_rank"] = float(rank)

        ranked_ids = sorted(fused, key=lambda chunk_id: (-fused[chunk_id]["rrf"], chunk_id))[:limit]
        records = self.chunks.get_many(ranked_ids)
        for record in records:
            scores = fused[record["chunk_id"]]
            record["retrieval_score"] = scores["rrf"]
            if "dense_score" in scores:
                record["dense_score"] = scores["dense_score"]
                record["dense_rank"] = int(scores["dense_rank"])
            if "keyword_score" in scores:
                record["keyword_score"] = scores["keyword_score"]
                record["keyword_rank"] = int(scores["keyword_rank"])
        return records
