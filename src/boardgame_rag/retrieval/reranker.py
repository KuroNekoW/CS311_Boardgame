"""Cross-encoder reranking for dense/BM25 candidate chunks."""

from __future__ import annotations

from typing import Any

from ..config import (
    RERANKER_BATCH_SIZE,
    RERANKER_DEVICE,
    RERANKER_MAX_LENGTH,
    RERANKER_MODEL_NAME,
)


class CrossEncoderReranker:
    """Score query/chunk pairs and return records in relevance order."""

    def __init__(
        self,
        *,
        model_name: str = RERANKER_MODEL_NAME,
        device: str | None = RERANKER_DEVICE,
        max_length: int = RERANKER_MAX_LENGTH,
        batch_size: int = RERANKER_BATCH_SIZE,
    ) -> None:
        if max_length < 1:
            raise ValueError("max_length must be positive")
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise RuntimeError(
                "sentence-transformers is required for reranking; install requirements.txt."
            ) from exc

        self.model = CrossEncoder(
            model_name,
            device=device,
            max_length=max_length,
        )
        self.batch_size = batch_size

    def rerank(
        self,
        query: str,
        records: list[dict[str, Any]],
        *,
        limit: int,
    ) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be positive")
        if not records:
            return []

        pairs = [(query, str(record.get("text", ""))) for record in records]
        scores = self.model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False,
        )
        if len(scores) != len(records):
            raise RuntimeError("Reranker returned a different number of scores than inputs")

        ranked: list[dict[str, Any]] = []
        for record, score in zip(records, scores):
            result = dict(record)
            result["rerank_score"] = float(score.item() if hasattr(score, "item") else score)
            ranked.append(result)
        ranked.sort(key=lambda record: (-record["rerank_score"], record["chunk_id"]))
        for rank, record in enumerate(ranked[:limit], start=1):
            record["rerank_rank"] = rank
        return ranked[:limit]
