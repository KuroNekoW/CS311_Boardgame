"""One-round Adaptive / Corrective RAG retrieval helper.

Supports two lightweight corrective triggers without extra LLM round-trips:
1. Low relevance / empty hits (``rerank_score < threshold`` or ``len(hits) == 0``):
   runs one relaxed fallback retrieval pass.
2. Multi-step dispute queries (compound questions joined by conjunctions,
   semicolons, or multiple ``?``): splits into at most ``max_subqueries``
   sub-queries, retrieves for each, and merges unique chunks by best score.
"""

from __future__ import annotations

import re
from typing import Any

from ..config import (
    ADAPTIVE_FALLBACK_MAX_SUBQUERIES,
    ADAPTIVE_RAG_ENABLED,
    ADAPTIVE_RERANK_SCORE_THRESHOLD,
)


_MULTI_QUESTION_SPLIT_RE = re.compile(
    r"(?:\?\s+|\s*;\s*|\s+(?:and also|and then|and what about|also,|additionally,|"
    r"đồng thời|sau đó|ngoài ra|còn nếu|và nếu)\s+)",
    re.IGNORECASE,
)


def _best_score(hits: list[dict[str, Any]]) -> float | None:
    if not hits:
        return None
    top = hits[0]
    raw = top.get("rerank_score")
    if raw is None:
        raw = top.get("retrieval_score")
    return float(raw) if raw is not None else None


def _rank_key(record: dict[str, Any]) -> tuple[float, float, str]:
    rerank = record.get("rerank_score")
    retrieval = float(record.get("retrieval_score", 0.0))
    primary = float(rerank) if rerank is not None else retrieval
    return (-primary, -retrieval, str(record.get("chunk_id", "")))


def split_dispute_subqueries(
    query: str,
    *,
    max_subqueries: int = ADAPTIVE_FALLBACK_MAX_SUBQUERIES,
) -> list[str]:
    """Split a compound/multi-step dispute question into concise sub-queries."""
    cleaned = query.strip()
    if not cleaned or max_subqueries < 2:
        return [cleaned] if cleaned else []

    parts = [
        part.strip(" ,;:?.\t\n")
        for part in _MULTI_QUESTION_SPLIT_RE.split(cleaned)
    ]
    subqueries: list[str] = []
    seen: set[str] = set()
    for part in parts:
        # Ignore tiny fragments that cannot stand alone as a retrieval query.
        if len(part.split()) < 4:
            continue
        key = part.casefold()
        if key not in seen:
            seen.add(key)
            subqueries.append(part)
        if len(subqueries) >= max_subqueries:
            break
    if len(subqueries) < 2:
        return [cleaned]
    return subqueries


def _merge_hits(
    *hit_lists: list[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    by_chunk: dict[str, dict[str, Any]] = {}
    for hits in hit_lists:
        for record in hits:
            chunk_id = str(record.get("chunk_id", ""))
            if not chunk_id:
                continue
            existing = by_chunk.get(chunk_id)
            if existing is None or _rank_key(record) < _rank_key(existing):
                by_chunk[chunk_id] = record
    merged = sorted(by_chunk.values(), key=_rank_key)
    return merged[:limit]


def _relax_keyword_query(query: str, keyword_query: str) -> str:
    """Build a focused lexical fallback query from preserved terms + content words."""
    tokens = re.findall(r"[A-Za-z0-9'-]+", f"{keyword_query} {query}")
    stop = {
        "a", "an", "the", "in", "on", "of", "to", "for", "with", "at", "by",
        "from", "can", "could", "does", "do", "is", "are", "was", "were",
        "be", "if", "when", "what", "which", "who", "how", "i", "my", "you",
        "your", "it", "this", "that", "or", "and", "not", "no", "yes", "may",
    }
    kept: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        low = token.casefold()
        if len(low) <= 2 or low in stop or low in seen:
            continue
        seen.add(low)
        kept.append(token)
        if len(kept) >= 12:
            break
    return " ".join(kept) if kept else query


def adaptive_retrieve(
    retriever: Any,
    query: str,
    *,
    limit: int,
    game_id: str | None = None,
    edition_id: str | None = None,
    expansion_id: str | None = None,
    keyword_query: str = "",
    rerank: bool = True,
    base_game_only: bool = True,
    enabled: bool = ADAPTIVE_RAG_ENABLED,
    rerank_threshold: float = ADAPTIVE_RERANK_SCORE_THRESHOLD,
    max_subqueries: int = ADAPTIVE_FALLBACK_MAX_SUBQUERIES,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run primary retrieval and at most 1 corrective/adaptive pass."""
    initial_hits = retriever.retrieve(
        query,
        limit=limit,
        game_id=game_id,
        edition_id=edition_id,
        expansion_id=expansion_id,
        keyword_query=keyword_query,
        rerank=rerank,
        base_game_only=base_game_only,
    )
    initial_top_score = _best_score(initial_hits)

    meta: dict[str, Any] = {
        "enabled": enabled,
        "triggered": False,
        "reason": None,
        "rounds": 1,
        "subqueries": [],
        "initial_top_score": initial_top_score,
        "final_top_score": initial_top_score,
        "threshold": rerank_threshold,
        "relaxed_filters": False,
    }
    if not enabled:
        return initial_hits, meta

    subqueries = split_dispute_subqueries(query, max_subqueries=max_subqueries)
    top_rerank = initial_hits[0].get("rerank_score") if initial_hits else None
    is_low_rerank = (
        rerank
        and bool(initial_hits)
        and top_rerank is not None
        and float(top_rerank) < rerank_threshold
    )
    is_empty = len(initial_hits) == 0
    is_multistep = len(subqueries) >= 2

    if not (is_empty or is_low_rerank or is_multistep):
        return initial_hits, meta

    # At most 1 corrective round.
    extra_lists: list[list[dict[str, Any]]] = []
    meta["triggered"] = True
    meta["rounds"] = 2

    if is_multistep and not is_empty:
        meta["reason"] = "multi_step_dispute"
        meta["subqueries"] = subqueries
        for sq in subqueries:
            sq_hits = retriever.retrieve(
                sq,
                limit=limit,
                game_id=game_id,
                edition_id=edition_id,
                expansion_id=expansion_id,
                keyword_query=keyword_query,
                rerank=rerank,
                base_game_only=base_game_only,
            )
            extra_lists.append(sq_hits)
    else:
        meta["reason"] = "no_hits" if is_empty else "low_rerank_score"
        relaxed_kw = _relax_keyword_query(query, keyword_query)
        meta["subqueries"] = [relaxed_kw]
        # Relax edition/expansion/base-game filters only when zero hits were returned
        # so base-game queries do not pull in unrelated expansion rules during low rerank.
        fallback_edition = None if is_empty else edition_id
        fallback_expansion = None if is_empty else expansion_id
        fallback_base_only = False if is_empty else base_game_only
        if is_empty:
            meta["relaxed_filters"] = True
        fallback_hits = retriever.retrieve(
            relaxed_kw,
            limit=max(limit * 2, limit),
            game_id=game_id,
            edition_id=fallback_edition,
            expansion_id=fallback_expansion,
            keyword_query=relaxed_kw,
            rerank=rerank,
            base_game_only=fallback_base_only,
        )
        extra_lists.append(fallback_hits)

    merged_hits = _merge_hits(initial_hits, *extra_lists, limit=limit)
    if not merged_hits and (edition_id or expansion_id or base_game_only):
        meta["reason"] = "final_safety_fallback"
        meta["relaxed_filters"] = True
        merged_hits = retriever.retrieve(
            query,
            limit=limit,
            game_id=game_id,
            edition_id=None,
            expansion_id=None,
            keyword_query="",
            rerank=rerank,
            base_game_only=False,
        )
    meta["final_top_score"] = _best_score(merged_hits)
    return merged_hits, meta
