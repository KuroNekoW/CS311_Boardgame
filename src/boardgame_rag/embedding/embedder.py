"""Encode retrieval chunks with a Sentence Transformers model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import CHUNKS_PATH, QDRANT_COLLECTION, QDRANT_UPSERT_BATCH_SIZE, QDRANT_URL
from .models import EmbeddingConfig


def read_chunks(path: Path) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
        if not isinstance(record, dict):
            raise ValueError(f"{path}:{line_number}: expected a JSON object")
        chunk_id = record.get("chunk_id")
        text = record.get("text")
        if not isinstance(chunk_id, str) or not chunk_id:
            raise ValueError(f"{path}:{line_number}: missing chunk_id")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{path}:{line_number}: chunk {chunk_id!r} has no text")
        if chunk_id in seen_ids:
            raise ValueError(f"{path}:{line_number}: duplicate chunk_id {chunk_id!r}")
        seen_ids.add(chunk_id)
        chunks.append(record)
    if not chunks:
        raise ValueError(f"No chunks found in {path}")
    return chunks


class EmbeddingRunner:
    """Create normalized passage vectors and query vectors with the same model."""

    def __init__(self, config: EmbeddingConfig | None = None) -> None:
        self.config = config or EmbeddingConfig()
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "sentence-transformers is required; install requirements.txt."
            ) from exc

        self.model = SentenceTransformer(self.config.model_name, device=self.config.device)
        self.model.max_seq_length = self.config.max_sequence_length
        self.model.tokenizer.model_max_length = max(
            1_000_000, self.config.max_sequence_length
        )
        dimension_getter = getattr(self.model, "get_embedding_dimension", None)
        if dimension_getter is None:
            dimension_getter = self.model.get_sentence_embedding_dimension
        actual_dimension = dimension_getter()
        if actual_dimension != self.config.dimension:
            raise ValueError(
                f"Model {self.config.model_name} outputs {actual_dimension} dimensions; "
                f"config expects {self.config.dimension}"
            )

    @property
    def device(self) -> str:
        return str(self.model.device)

    def _token_lengths(self, texts: list[str]) -> list[int]:
        tokenizer = self.model.tokenizer
        return [
            len(tokenizer(text, add_special_tokens=True, truncation=False)["input_ids"])
            for text in texts
        ]

    def encode_query(self, query: str) -> list[float]:
        """Encode the translated English query using BGE's retrieval instruction."""
        if not query or not query.strip():
            raise ValueError("query must contain non-whitespace text")
        vector = self.model.encode(
            self.config.query_prefix + query.strip(),
            normalize_embeddings=self.config.normalize,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return vector.tolist()

    def index_chunks(
        self,
        chunks_path: Path = CHUNKS_PATH,
        *,
        qdrant_url: str = QDRANT_URL,
        collection: str = QDRANT_COLLECTION,
        recreate: bool = False,
    ) -> dict[str, Any]:
        """Encode chunks directly into Qdrant without storing text in its payload."""
        chunks = read_chunks(chunks_path)
        texts = [chunk["text"] for chunk in chunks]
        lengths = self._token_lengths(texts)
        oversized = [
            (chunk["chunk_id"], length)
            for chunk, length in zip(chunks, lengths)
            if length > self.config.max_sequence_length
        ]
        if oversized:
            sample = ", ".join(f"{chunk_id} ({length} tokens)" for chunk_id, length in oversized[:10])
            raise ValueError(
                f"{len(oversized)} chunks exceed the model's {self.config.max_sequence_length}-token limit; "
                f"no Qdrant points were written. Re-chunk or review: {sample}"
            )

        from ..retrieval.qdrant_store import QdrantStore

        qdrant = QdrantStore(
            url=qdrant_url,
            collection=collection,
            dimension=self.config.dimension,
        )
        qdrant.ensure_collection(recreate=recreate)
        for start in range(0, len(chunks), self.config.batch_size):
            batch = chunks[start : start + self.config.batch_size]
            vectors = self.model.encode(
                [chunk["text"] for chunk in batch],
                batch_size=self.config.batch_size,
                normalize_embeddings=self.config.normalize,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            if len(vectors) != len(batch):
                raise ValueError(f"Model returned {len(vectors)} vectors for {len(batch)} chunks")
            points = []
            for chunk, vector in zip(batch, vectors):
                values = vector.tolist()
                if len(values) != self.config.dimension:
                    raise ValueError(
                        f"{chunk['chunk_id']} produced {len(values)} values, "
                        f"expected {self.config.dimension}"
                    )
                points.append(qdrant.make_point(chunk, values))
            for offset in range(0, len(points), QDRANT_UPSERT_BATCH_SIZE):
                qdrant.upsert(points[offset : offset + QDRANT_UPSERT_BATCH_SIZE])
            print(f"indexed={min(start + len(batch), len(chunks))}/{len(chunks)}", flush=True)

        return {
            "chunks": len(chunks),
            "model_name": self.config.model_name,
            "dimension": self.config.dimension,
            "device": self.device,
            "normalized": self.config.normalize,
            "qdrant_url": qdrant_url,
            "collection": collection,
            "points": len(chunks),
            "chunk_store": str(chunks_path),
            "text_stored_in_qdrant": False,
        }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Encode chunks and index vectors in Qdrant")
    parser.add_argument("--input", type=Path, default=CHUNKS_PATH, help="Input chunks JSONL")
    parser.add_argument("--batch-size", type=int, default=EmbeddingConfig().batch_size)
    parser.add_argument("--device", default=EmbeddingConfig().device, help="Sentence Transformers device, e.g. cuda or cpu")
    parser.add_argument("--qdrant-url", default=QDRANT_URL)
    parser.add_argument("--collection", default=QDRANT_COLLECTION)
    parser.add_argument("--recreate", action="store_true", help="Delete and rebuild the configured collection")
    args = parser.parse_args(argv)

    config = EmbeddingConfig(batch_size=args.batch_size, device=args.device)
    runner = EmbeddingRunner(config)
    print(f"model={config.model_name}; device={runner.device}; dimension={config.dimension}")
    summary = runner.index_chunks(
        args.input,
        qdrant_url=args.qdrant_url,
        collection=args.collection,
        recreate=args.recreate,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0
