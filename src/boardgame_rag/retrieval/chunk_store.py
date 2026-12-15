"""Lookup full chunk records from the canonical chunk JSONL store."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import CHUNKS_PATH


class ChunkStore:
    """Load chunk text and provenance once, then resolve IDs in retrieval order."""

    def __init__(self, path: Path = CHUNKS_PATH) -> None:
        self.path = path
        self._chunks: dict[str, dict[str, Any]] | None = None
        self._section_chunks: dict[str, list[dict[str, Any]]] | None = None

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._chunks is None:
            chunks: dict[str, dict[str, Any]] = {}
            for line_number, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{self.path}:{line_number}: invalid JSON: {exc}") from exc
                chunk_id = record.get("chunk_id") if isinstance(record, dict) else None
                if not isinstance(chunk_id, str) or not chunk_id:
                    raise ValueError(f"{self.path}:{line_number}: missing chunk_id")
                if chunk_id in chunks:
                    raise ValueError(f"{self.path}:{line_number}: duplicate chunk_id {chunk_id!r}")
                chunks[chunk_id] = record
            self._chunks = chunks
            grouped: dict[str, list[dict[str, Any]]] = {}
            for record in chunks.values():
                section_id = record.get("section_id")
                if isinstance(section_id, str):
                    grouped.setdefault(section_id, []).append(record)
            for records in grouped.values():
                records.sort(key=self._chunk_number)
            self._section_chunks = grouped
        return self._chunks

    @staticmethod
    def _chunk_number(record: dict[str, Any]) -> int:
        match = re.search(r"::chunk(\d+)$", str(record.get("chunk_id", "")))
        return int(match.group(1)) if match else 0

    def get_many(self, chunk_ids: list[str]) -> list[dict[str, Any]]:
        """Return full records in the given order; fail on stale vector IDs."""
        chunks = self._load()
        missing = [chunk_id for chunk_id in chunk_ids if chunk_id not in chunks]
        if missing:
            raise KeyError(
                "Qdrant returned chunk IDs missing from the chunk store: "
                + ", ".join(missing[:10])
            )
        return [dict(chunks[chunk_id]) for chunk_id in chunk_ids]

    def get_all(self) -> list[dict[str, Any]]:
        """Return all canonical chunks for building a local keyword index."""
        return [dict(record) for record in self._load().values()]

    def get_neighbors(self, chunk_id: str, *, window: int = 1) -> list[dict[str, Any]]:
        """Return preceding/following chunks from the same extracted section."""
        if window < 0:
            raise ValueError("window must be non-negative")
        chunks = self._load()
        record = chunks.get(chunk_id)
        if record is None:
            raise KeyError(f"Chunk {chunk_id!r} is missing from {self.path}")
        if window == 0:
            return []
        section_id = record.get("section_id")
        records = (self._section_chunks or {}).get(section_id, [])
        position = next((i for i, item in enumerate(records) if item["chunk_id"] == chunk_id), None)
        if position is None:
            return []
        start = max(0, position - window)
        end = min(len(records), position + window + 1)
        return [dict(item) for i, item in enumerate(records[start:end], start) if i != position]
