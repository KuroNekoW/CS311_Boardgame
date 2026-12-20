"""Select, deduplicate, and cite retrieved chunks for an answer model."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from ..config import (
    CONTEXT_MAX_CHARS,
    CONTEXT_NEIGHBOR_SCORE_FACTOR,
    CONTEXT_NEIGHBOR_WINDOW,
    CONTEXT_REORDER_STRATEGY,
)
from ..retrieval import ChunkStore


AUTHORITY_PRIORITY = {
    "publisher_official": 4,
    "official_organized_play": 3,
    "secondary_reference": 2,
    "community": 1,
    "unknown": 0,
}


def _content_key(record: dict[str, Any]) -> str:
    content_hash = record.get("content_hash")
    if isinstance(content_hash, str) and content_hash:
        return content_hash
    normalized = re.sub(r"\s+", " ", str(record.get("text", ""))).strip().casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _source_key(record: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(record.get("source_url") or ""),
        str(record.get("doc_id") or ""),
        str(record.get("edition_id") or record.get("edition") or ""),
        str(record.get("expansion_id") or ""),
    )


def _matches_filters(
    record: dict[str, Any],
    *,
    game_id: str | None,
    edition_id: str | None,
    expansion_id: str | None,
) -> bool:
    return (
        (not game_id or record.get("game_id") == game_id)
        and (not edition_id or record.get("edition_id") == edition_id)
        and (not expansion_id or record.get("expansion_id") == expansion_id)
    )


def _trim_repeated_overlap(
    candidate: dict[str, Any],
    included: list[dict[str, Any]],
) -> dict[str, Any]:
    """Remove exact repeated Markdown blocks shared by overlapping chunks."""
    section_id = candidate.get("section_id")
    body = candidate.get("markdown_content")
    if not isinstance(section_id, str) or not isinstance(body, str):
        return candidate
    start = candidate.get("source_line_start")
    end = candidate.get("source_line_end")
    if not isinstance(start, int) or not isinstance(end, int):
        return candidate

    repeated_blocks: set[str] = set()
    for prior in included:
        if prior.get("section_id") != section_id:
            continue
        prior_start = prior.get("source_line_start")
        prior_end = prior.get("source_line_end")
        if not isinstance(prior_start, int) or not isinstance(prior_end, int):
            continue
        if max(start, prior_start) > min(end, prior_end):
            continue
        prior_body = prior.get("markdown_content")
        if isinstance(prior_body, str):
            repeated_blocks.update(
                block.strip() for block in prior_body.split("\n\n") if block.strip()
            )

    if not repeated_blocks:
        return candidate
    body_blocks = [block.strip() for block in body.split("\n\n") if block.strip()]
    remaining = [block for block in body_blocks if block not in repeated_blocks]
    if len(remaining) == len(body_blocks):
        return candidate

    updated = dict(candidate)
    new_body = "\n\n".join(remaining)
    old_text = str(candidate.get("text", ""))
    body_position = old_text.rfind(body)
    updated["markdown_content"] = new_body
    updated["text"] = (
        old_text[:body_position] + new_body if body_position >= 0 else new_body
    )
    return updated


def reorder_context_blocks(blocks: list[str], strategy: str = CONTEXT_REORDER_STRATEGY) -> list[str]:
    """Reorder formatted context blocks to reduce lost-in-the-middle effects.

    With ``strategy="edges"`` and 3+ blocks, ranks ``[0, 1, 2, 3, 4]`` are
    arranged as ``[0, 2, 4, 3, 1]`` so the two strongest passages sit at the
    start and end of the prompt.
    """
    if strategy == "relevance" or len(blocks) <= 2:
        return list(blocks)
    if strategy != "edges":
        raise ValueError(f"Unsupported context reorder strategy: {strategy!r}")
    front: list[str] = []
    back: list[str] = []
    for index, block in enumerate(blocks):
        if index % 2 == 0:
            front.append(block)
        else:
            back.append(block)
    back.reverse()
    return front + back


class ContextAssembler:
    """Build a bounded context bundle, preserving citation and edition metadata."""

    def __init__(
        self,
        chunk_store: ChunkStore | None = None,
        *,
        max_chars: int = CONTEXT_MAX_CHARS,
        neighbor_window: int = CONTEXT_NEIGHBOR_WINDOW,
        neighbor_score_factor: float = CONTEXT_NEIGHBOR_SCORE_FACTOR,
        reorder_strategy: str = CONTEXT_REORDER_STRATEGY,
    ) -> None:
        if max_chars < 1:
            raise ValueError("max_chars must be positive")
        if neighbor_window < 0:
            raise ValueError("neighbor_window must be non-negative")
        if not 0 <= neighbor_score_factor <= 1:
            raise ValueError("neighbor_score_factor must be between 0 and 1")
        if reorder_strategy not in {"relevance", "edges"}:
            raise ValueError("reorder_strategy must be 'relevance' or 'edges'")
        self.chunk_store = chunk_store or ChunkStore()
        self.max_chars = max_chars
        self.neighbor_window = neighbor_window
        self.neighbor_score_factor = neighbor_score_factor
        self.reorder_strategy = reorder_strategy

    def build(
        self,
        retrieved_chunks: list[dict[str, Any]],
        *,
        game_id: str | None = None,
        edition_id: str | None = None,
        expansion_id: str | None = None,
        base_game_only: bool = False,
        include_neighbors: bool = True,
    ) -> dict[str, Any]:
        candidates: list[dict[str, Any]] = []
        for record in retrieved_chunks:
            if not _matches_filters(
                record,
                game_id=game_id,
                edition_id=edition_id,
                expansion_id=expansion_id,
            ):
                continue
            if base_game_only and (
                record.get("expansion_id")
                or record.get("doc_type") not in {"base_rules", "overview", "faq_errata"}
            ):
                continue
            primary = dict(record)
            primary["context_relation"] = "retrieved"
            primary["context_selection_score"] = float(
                record.get("rerank_score", record.get("retrieval_score", 0.0))
            )
            candidates.append(primary)
            if not include_neighbors or not self.neighbor_window:
                continue
            parent_score = float(
                record.get("rerank_score", record.get("retrieval_score", 0.0))
            )
            for neighbor in self.chunk_store.get_neighbors(
                str(record.get("chunk_id", "")), window=self.neighbor_window
            ):
                if _matches_filters(
                    neighbor,
                    game_id=game_id,
                    edition_id=edition_id,
                    expansion_id=expansion_id,
                ):
                    if base_game_only and (
                        neighbor.get("expansion_id")
                        or neighbor.get("doc_type") not in {"base_rules", "overview", "faq_errata"}
                    ):
                        continue
                    neighbor["retrieval_score"] = float(record.get("retrieval_score", 0.0)) * self.neighbor_score_factor
                    neighbor["context_selection_score"] = parent_score * self.neighbor_score_factor
                    neighbor["context_relation"] = "adjacent"
                    candidates.append(neighbor)

        candidates.sort(
            key=lambda record: (
                -float(record.get("context_selection_score", record.get("retrieval_score", 0.0))),
                -AUTHORITY_PRIORITY.get(str(record.get("source_tier", "unknown")), 0),
                str(record.get("chunk_id", "")),
            )
        )

        included: list[dict[str, Any]] = []
        included_keys: set[str] = set()
        sources: list[dict[str, Any]] = []
        source_ids: dict[tuple[str, str, str, str], str] = {}
        sources_by_id: dict[str, dict[str, Any]] = {}
        context_parts: list[str] = []
        skipped_chunk_ids: list[str] = []
        deduplicated_chunk_ids: list[str] = []
        used_chars = 0

        for candidate in candidates:
            record = _trim_repeated_overlap(candidate, included)
            chunk_id = str(record.get("chunk_id", ""))
            if not str(record.get("markdown_content", "")).strip():
                deduplicated_chunk_ids.append(chunk_id)
                continue
            key = _content_key(record)
            if key in included_keys:
                deduplicated_chunk_ids.append(chunk_id)
                continue
            source_key = _source_key(record)
            source_id = source_ids.get(source_key)
            new_source = source_id is None
            if new_source:
                source_id = f"S{len(sources) + 1}"

            edition = record.get("edition_id") or record.get("edition") or "unknown"
            expansion = record.get("expansion_id") or "unknown"
            retrieval_score = float(record.get("retrieval_score", 0.0))
            rerank_score = record.get("rerank_score")
            rerank_label = (
                f" | rerank_score={float(rerank_score):.6f}"
                if rerank_score is not None
                else ""
            )
            header = (
                f"[{source_id} | chunk={chunk_id} | edition={edition} "
                f"| expansion={expansion} | tier={record.get('source_tier', 'unknown')} "
                f"| score={retrieval_score:.6f}{rerank_label} "
                f"| relation={record.get('context_relation', 'retrieved')}]"
            )
            block = header + "\n" + str(record.get("text", "")).strip()
            extra_chars = len(block) + (2 if context_parts else 0)
            if used_chars + extra_chars > self.max_chars:
                skipped_chunk_ids.append(chunk_id)
                continue

            if new_source:
                source_ids[source_key] = source_id
                source_record = {
                    "source_id": source_id,
                    "doc_id": record.get("doc_id"),
                    "game_id": record.get("game_id"),
                    "game_name": record.get("game_name"),
                    "title": record.get("title"),
                    "source_url": record.get("source_url"),
                    "source_name": record.get("source_name"),
                    "source_tier": record.get("source_tier", "unknown"),
                    "rights_status": record.get("rights_status"),
                    "edition": record.get("edition"),
                    "edition_id": record.get("edition_id"),
                    "expansion_id": record.get("expansion_id"),
                    "chunk_ids": [],
                }
                sources.append(source_record)
                sources_by_id[source_id] = source_record
            source_record = sources_by_id[source_id]
            source_record["chunk_ids"].append(chunk_id)
            included_keys.add(key)
            included.append(record)
            context_parts.append(block)
            used_chars += extra_chars

        game_ids = {str(record.get("game_id")) for record in included if record.get("game_id")}
        editions = {
            str(record.get("edition_id") or record.get("edition"))
            for record in included
            if record.get("edition_id") or record.get("edition")
        }
        missing_edition = any(
            not (record.get("edition_id") or record.get("edition"))
            for record in included
        )
        expansions = {str(record.get("expansion_id")) for record in included if record.get("expansion_id")}
        missing_expansion = any(not record.get("expansion_id") for record in included)
        warnings = []
        if len(game_ids) > 1:
            warnings.append("Context contains multiple games; do not combine their rules.")
        if included and edition_id is None and missing_edition:
            warnings.append("Edition metadata is missing for some context; do not claim a specific edition.")
        if edition_id is None and (len(editions) > 1 or (editions and missing_edition)):
            warnings.append("Context contains multiple editions; keep each citation tied to its edition.")
        if expansion_id is None and (len(expansions) > 1 or (expansions and missing_expansion)):
            warnings.append("Context contains multiple expansion scopes; verify expansion applicability.")
        official_tiers = {"publisher_official", "official_organized_play"}
        if included and not any(record.get("source_tier") in official_tiers for record in included):
            warnings.append("No publisher/official source is included; verify rules against the applicable official edition.")

        included_chunks = [
            {
                "chunk_id": record.get("chunk_id"),
                "source_id": source_ids[_source_key(record)],
                "retrieval_score": record.get("retrieval_score"),
                "rerank_score": record.get("rerank_score"),
                "context_relation": record.get("context_relation", "retrieved"),
                "source_tier": record.get("source_tier", "unknown"),
                "edition_id": record.get("edition_id"),
                "expansion_id": record.get("expansion_id"),
            }
            for record in included
        ]

        ordered_parts = reorder_context_blocks(context_parts, strategy=self.reorder_strategy)
        return {
            "context_text": "\n\n".join(ordered_parts),
            "sources": sources,
            "included_chunks": included_chunks,
            "included_chunk_ids": [record.get("chunk_id") for record in included],
            "skipped_chunk_ids": skipped_chunk_ids,
            "deduplicated_chunk_ids": deduplicated_chunk_ids,
            "character_count": used_chars,
            "max_chars": self.max_chars,
            "reorder_strategy": self.reorder_strategy,
            "warnings": warnings,
        }
