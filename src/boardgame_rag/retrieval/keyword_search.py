"""In-memory BM25 keyword search over the canonical chunk store."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any


TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:['’][a-z0-9]+)?")


def tokenize(text: str) -> list[str]:
    """Normalize English rule text and queries into searchable terms."""
    return TOKEN_PATTERN.findall(text.casefold())


class BM25Index:
    """Small-corpus BM25 index with metadata filters matching Qdrant filters."""

    def __init__(
        self,
        chunks: list[dict[str, Any]],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        if k1 <= 0:
            raise ValueError("BM25 k1 must be positive")
        if not 0 <= b <= 1:
            raise ValueError("BM25 b must be between 0 and 1")
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.term_frequencies: list[Counter[str]] = []
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.document_frequencies: Counter[str] = Counter()
        lengths = []

        for index, chunk in enumerate(chunks):
            terms = tokenize(str(chunk.get("text", "")))
            frequencies = Counter(terms)
            self.term_frequencies.append(frequencies)
            lengths.append(len(terms))
            for term, frequency in frequencies.items():
                self.postings[term].append((index, frequency))
                self.document_frequencies[term] += 1

        self.document_count = len(chunks)
        self.average_length = sum(lengths) / self.document_count if self.document_count else 0.0
        self.lengths = lengths

    @staticmethod
    def _matches(
        chunk: dict[str, Any],
        filters: dict[str, str | None],
    ) -> bool:
        return all(not expected or chunk.get(field) == expected for field, expected in filters.items())

    def search(
        self,
        query: str,
        *,
        limit: int = 50,
        game_id: str | None = None,
        edition_id: str | None = None,
        expansion_id: str | None = None,
        base_game_only: bool = False,
    ) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be positive")
        terms = tokenize(query)
        if not terms or not self.document_count:
            return []

        filters = {
            "game_id": game_id,
            "edition_id": edition_id,
            "expansion_id": expansion_id,
        }
        scores: defaultdict[int, float] = defaultdict(float)
        for term, query_frequency in Counter(terms).items():
            document_frequency = self.document_frequencies.get(term, 0)
            if not document_frequency:
                continue
            inverse_frequency = math.log(
                1.0
                + (self.document_count - document_frequency + 0.5)
                / (document_frequency + 0.5)
            )
            for index, term_frequency in self.postings[term]:
                chunk = self.chunks[index]
                if base_game_only and (
                    chunk.get("expansion_id")
                    or chunk.get("doc_type") not in {"base_rules", "overview", "faq_errata"}
                ):
                    continue
                if not self._matches(chunk, filters):
                    continue
                length_norm = 1.0 - self.b + self.b * self.lengths[index] / max(self.average_length, 1.0)
                term_score = inverse_frequency * (
                    term_frequency * (self.k1 + 1.0)
                    / (term_frequency + self.k1 * length_norm)
                )
                scores[index] += query_frequency * term_score

        ranked = sorted(scores.items(), key=lambda pair: (-pair[1], self.chunks[pair[0]]["chunk_id"]))
        return [
            {"chunk_id": self.chunks[index]["chunk_id"], "score": score}
            for index, score in ranked[:limit]
        ]
