"""Prompt and adapter interface for query normalization/translation."""

from __future__ import annotations

import json
from typing import Protocol

from ..config import (
    DEFAULT_SEARCH_LANGUAGE,
    DEFAULT_USER_LANGUAGE,
    QUERY_REWRITE_MAX_OUTPUT_TOKENS,
    QUERY_REWRITE_ENABLED,
    QUERY_REWRITE_MODEL,
    QUERY_REWRITE_TEMPERATURE,
)
from .models import QueryClassification, QueryRewriteResult


QUERY_REWRITE_SCHEMA = {
    "type": "object",
    "properties": {
        "normalized_query": {"type": "string"},
        "translated_query": {"type": "string"},
        "preserved_terms": {"type": "array", "items": {"type": "string"}},
        "ambiguous_terms": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["normalized_query", "translated_query", "preserved_terms", "ambiguous_terms"],
    "additionalProperties": False,
}


SYSTEM_PROMPT = """You rewrite board-game questions for retrieval.
First normalize the user's wording in the source language; then translate that
normalized query into the target language. Return only one JSON object with
normalized_query, translated_query, preserved_terms, and ambiguous_terms.

Preserve the user's intent, negation, quantities, timing, conditions, and
uncertainty. Use supplied game terminology consistently. Keep game, card,
component, action, and expansion names in their original spelling in both
queries when translating them would make retrieval less reliable. Do not
answer the rules question, add facts, resolve ambiguity, or invent terminology.
If a phrase is unclear, keep its meaning conservative and list it in
ambiguous_terms. The normalized query must remain in the source language; the
translated query must be in the target language."""


class TextGenerationAdapter(Protocol):
    """Minimal interface a local or hosted small-LLM adapter must implement."""

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_output_tokens: int,
        temperature: float,
    ) -> str: ...


def build_rewrite_prompt(
    query: str,
    classification: QueryClassification | None = None,
    source_language: str = DEFAULT_USER_LANGUAGE,
    target_language: str = DEFAULT_SEARCH_LANGUAGE,
) -> str:
    """Build a bounded prompt with only catalog hints already found locally."""
    context: dict[str, object] = {
        "source_language": source_language,
        "target_language": target_language,
    }
    if classification:
        context.update(
            {
                "intent_hint": classification.intent,
                "phase_hint": classification.play_phase,
                "game_candidates": [
                    {"game_id": game.game_id, "game_name": game.game_name, "matched_alias": game.matched_alias}
                    for game in classification.game_candidates
                ],
                "edition_hint": classification.edition_hint,
                "expansion_hint": classification.expansion_hint,
            }
        )
    payload = {"query": query, "context": context}
    return "Rewrite this query without answering it.\n" + json.dumps(payload, ensure_ascii=False)


def normalize_and_translate_query(
    query: str,
    adapter: TextGenerationAdapter,
    classification: QueryClassification | None = None,
    *,
    model: str | None = QUERY_REWRITE_MODEL,
    enabled: bool = QUERY_REWRITE_ENABLED,
    source_language: str = DEFAULT_USER_LANGUAGE,
    target_language: str = DEFAULT_SEARCH_LANGUAGE,
) -> QueryRewriteResult:
    """Normalize then translate in one structured LLM call; retain original text."""
    if not query or not query.strip():
        raise ValueError("query must contain non-whitespace text")
    if not enabled:
        raise RuntimeError("Query rewriting is disabled; configure and enable a small-LLM adapter first")
    if not model:
        raise ValueError("Configure QUERY_REWRITE_MODEL before enabling query rewriting")

    raw = adapter.generate(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=build_rewrite_prompt(query.strip(), classification, source_language, target_language),
        model=model,
        max_output_tokens=QUERY_REWRITE_MAX_OUTPUT_TOKENS,
        temperature=QUERY_REWRITE_TEMPERATURE,
    )
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Query rewriter returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("Query rewriter output must be a JSON object")

    normalized = data.get("normalized_query")
    translated = data.get("translated_query")
    if not isinstance(normalized, str) or not normalized.strip():
        raise ValueError("Query rewriter output is missing normalized_query")
    if not isinstance(translated, str) or not translated.strip():
        raise ValueError("Query rewriter output is missing translated_query")
    preserved = data.get("preserved_terms", [])
    ambiguous = data.get("ambiguous_terms", [])
    if not isinstance(preserved, list) or not all(isinstance(item, str) for item in preserved):
        raise ValueError("preserved_terms must be a list of strings")
    if not isinstance(ambiguous, list) or not all(isinstance(item, str) for item in ambiguous):
        raise ValueError("ambiguous_terms must be a list of strings")

    return QueryRewriteResult(
        original_query=query.strip(),
        normalized_query=normalized.strip(),
        translated_query=translated.strip(),
        source_language=source_language,
        target_language=target_language,
        preserved_terms=preserved,
        ambiguous_terms=ambiguous,
        model_name=model,
    )
