"""Join vector search hits to canonical chunk text and metadata."""

from __future__ import annotations

from typing import Any

from ..config import (
    RERANKER_CANDIDATE_LIMIT,
    RETRIEVAL_BM25_B,
    RETRIEVAL_BM25_K1,
    RETRIEVAL_CANDIDATE_LIMIT,
    RETRIEVAL_RRF_K,
)
from ..embedding import EmbeddingRunner
from .chunk_store import ChunkStore
from .keyword_search import BM25Index
from .qdrant_store import QdrantStore
from .reranker import CrossEncoderReranker

BASE_GAME_DOC_TYPES = {"base_rules", "overview", "faq_errata"}


def _is_base_game_record(record: dict[str, Any]) -> bool:
    return not record.get("expansion_id") and record.get("doc_type") in BASE_GAME_DOC_TYPES


class Retriever:
    def __init__(
        self,
        *,
        embedder: EmbeddingRunner | None = None,
        vectors: QdrantStore | None = None,
        chunks: ChunkStore | None = None,
        reranker: CrossEncoderReranker | None = None,
        candidate_limit: int = RETRIEVAL_CANDIDATE_LIMIT,
        rerank_candidate_limit: int = RERANKER_CANDIDATE_LIMIT,
        rrf_k: int = RETRIEVAL_RRF_K,
    ) -> None:
        if candidate_limit < 1:
            raise ValueError("candidate_limit must be positive")
        if rerank_candidate_limit < 1:
            raise ValueError("rerank_candidate_limit must be positive")
        if rrf_k < 1:
            raise ValueError("rrf_k must be positive")
        self.embedder = embedder or EmbeddingRunner()
        self.vectors = vectors or QdrantStore()
        self.chunks = chunks or ChunkStore()
        self.reranker = reranker
        self.candidate_limit = candidate_limit
        self.rerank_candidate_limit = rerank_candidate_limit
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
        rerank: bool = True,
        base_game_only: bool = False,
    ) -> list[dict[str, Any]]:
        query_vector = self.embedder.encode_query(translated_query)
        candidate_count = max(limit, self.candidate_limit)
        dense_hits = self.vectors.search(
            query_vector,
            limit=candidate_count,
            game_id=game_id,
            edition_id=edition_id,
            expansion_id=expansion_id,
        )
        if dense_only:
            hits = dense_hits[:candidate_count]
            records = self.chunks.get_many([hit.chunk_id for hit in hits])
            if base_game_only:
                kept = [(record, hit) for record, hit in zip(records, hits) if _is_base_game_record(record)]
                records = [record for record, _ in kept]
                hits = [hit for _, hit in kept]
            for record, hit in zip(records, hits):
                record["retrieval_score"] = hit.score
                record["dense_score"] = hit.score
            return self._rerank(translated_query, records, limit=limit) if rerank else records[:limit]

        if self._keyword_index is None:
            self._keyword_index = BM25Index(
                self.chunks.get_all(),
                k1=RETRIEVAL_BM25_K1,
                b=RETRIEVAL_BM25_B,
            )
        keyword_hits = self._keyword_index.search(
            " ".join(part for part in (keyword_query, translated_query) if part),
            limit=candidate_count,
            game_id=game_id,
            edition_id=edition_id,
            expansion_id=expansion_id,
            base_game_only=base_game_only,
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

        ranked_ids = sorted(
            fused,
            key=lambda chunk_id: (-fused[chunk_id]["rrf"], chunk_id),
        )[:candidate_count]
        records = self.chunks.get_many(ranked_ids)
        if base_game_only:
            records = [record for record in records if _is_base_game_record(record)]
        for record in records:
            scores = fused[record["chunk_id"]]
            record["retrieval_score"] = scores["rrf"]
            if "dense_score" in scores:
                record["dense_score"] = scores["dense_score"]
                record["dense_rank"] = int(scores["dense_rank"])
            if "keyword_score" in scores:
                record["keyword_score"] = scores["keyword_score"]
                record["keyword_rank"] = int(scores["keyword_rank"])
        return self._rerank(translated_query, records, limit=limit) if rerank else records[:limit]

    def _rerank(
        self,
        query: str,
        records: list[dict[str, Any]],
        *,
        limit: int,
    ) -> list[dict[str, Any]]:
        if self.reranker is None:
            self.reranker = CrossEncoderReranker()
        rerank_pool = records[: max(limit, self.rerank_candidate_limit)]
        return self.reranker.rerank(query, rerank_pool, limit=limit)
