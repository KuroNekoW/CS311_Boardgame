"""Qdrant collection operations for vectors and compact filter payloads."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from ..config import (
    EMBEDDING_DIMENSION,
    QDRANT_COLLECTION,
    QDRANT_TIMEOUT_SECONDS,
    QDRANT_URL,
)


@dataclass(frozen=True)
class SearchHit:
    chunk_id: str
    score: float


class QdrantStore:
    """Store vectors in Qdrant; keep full text and rich metadata elsewhere."""

    def __init__(
        self,
        url: str = QDRANT_URL,
        collection: str = QDRANT_COLLECTION,
        timeout: int = QDRANT_TIMEOUT_SECONDS,
        dimension: int = EMBEDDING_DIMENSION,
    ) -> None:
        try:
            from qdrant_client import QdrantClient
        except ImportError as exc:
            raise RuntimeError("Install requirements.txt for Qdrant support") from exc
        self._models = __import__("qdrant_client.models", fromlist=["models"])
        self.client = QdrantClient(url=url, timeout=timeout)
        self.collection = collection
        self.dimension = dimension

    def ensure_collection(self, *, recreate: bool = False) -> None:
        models = self._models
        exists = self.client.collection_exists(self.collection)
        if exists and recreate:
            self.client.delete_collection(self.collection)
            exists = False
        if not exists:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=models.VectorParams(
                    size=self.dimension,
                    distance=models.Distance.COSINE,
                ),
            )
            for field_name in ("game_id", "edition_id", "expansion_id"):
                self.client.create_payload_index(
                    collection_name=self.collection,
                    field_name=field_name,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
            return

        info = self.client.get_collection(self.collection)
        vectors_config = info.config.params.vectors
        if getattr(vectors_config, "size", None) != self.dimension:
            raise ValueError(
                f"Collection {self.collection!r} has vector size "
                f"{getattr(vectors_config, 'size', None)}, expected {self.dimension}; "
                "use --recreate to rebuild it"
            )

    @staticmethod
    def point_id(chunk_id: str) -> str:
        """Stable Qdrant UUID so rerunning an index updates the same point."""
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"boardgame-rag:{chunk_id}"))

    def make_point(self, chunk: dict[str, Any], vector: list[float]):
        payload = {"chunk_id": chunk["chunk_id"]}
        # Small fields support Qdrant filtering; chunk JSONL remains canonical.
        for field_name in ("game_id", "edition_id", "expansion_id"):
            value = chunk.get(field_name)
            if isinstance(value, str) and value:
                payload[field_name] = value
        return self._models.PointStruct(
            id=self.point_id(chunk["chunk_id"]),
            vector=vector,
            payload=payload,
        )

    def upsert(self, points: list[Any], *, wait: bool = True) -> None:
        if points:
            self.client.upsert(
                collection_name=self.collection,
                points=points,
                wait=wait,
            )

    def search(
        self,
        vector: list[float],
        *,
        limit: int = 5,
        game_id: str | None = None,
        edition_id: str | None = None,
        expansion_id: str | None = None,
    ) -> list[SearchHit]:
        if limit < 1:
            raise ValueError("limit must be positive")
        conditions = [
            self._models.FieldCondition(key=key, match=self._models.MatchValue(value=value))
            for key, value in (
                ("game_id", game_id),
                ("edition_id", edition_id),
                ("expansion_id", expansion_id),
            )
            if value
        ]
        query_filter = self._models.Filter(must=conditions) if conditions else None
        response = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=["chunk_id"],
            with_vectors=False,
        )
        hits = []
        for point in response.points:
            chunk_id = (point.payload or {}).get("chunk_id")
            if not isinstance(chunk_id, str):
                raise ValueError(f"Qdrant point {point.id} has no chunk_id payload")
            hits.append(SearchHit(chunk_id=chunk_id, score=float(point.score)))
        return hits
