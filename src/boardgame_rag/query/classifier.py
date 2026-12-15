"""Catalog-assisted, rule-based classification of board-game questions.

This module makes cautious lexical guesses only. It does not translate the
query, resolve edition identifiers, or decide disputed rules.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Iterable

from ..config import DEFAULT_SEARCH_LANGUAGE, GAMES_METADATA_PATH, QUERY_GAME_MATCH_MIN_CHARS
from .models import GameCandidate, PlayPhase, QueryClassification, QueryIntent


_STOP_GAME_ALIASES = {"go", "war", "life", "one", "the"}


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).split())


def _contains(normalized_query: str, phrase: str) -> bool:
    normalized_phrase = normalize_text(phrase)
    return bool(normalized_phrase) and f" {normalized_phrase} " in f" {normalized_query} "


def _read_catalog(catalog: Iterable[dict] | None) -> list[dict]:
    if catalog is not None:
        return list(catalog)
    records = []
    with GAMES_METADATA_PATH.open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid game catalog JSONL at line {line_number}") from exc
    return records


def _game_candidates(query: str, catalog: Iterable[dict]) -> list[GameCandidate]:
    normalized_query = normalize_text(query)
    alias_matches: list[tuple[int, int, str, dict]] = []
    for game in catalog:
        aliases = [game.get("game_name", ""), *game.get("alternate_names", [])]
        for alias in set(aliases):
            normalized_alias = normalize_text(alias)
            if len(normalized_alias) < QUERY_GAME_MATCH_MIN_CHARS or normalized_alias in _STOP_GAME_ALIASES:
                continue
            needle = f" {normalized_alias} "
            haystack = f" {normalized_query} "
            start = haystack.find(needle)
            if start >= 0:
                alias_matches.append((start, start + len(needle), alias, game))

    # Prefer a full title over a shorter title that is wholly inside it.
    filtered = []
    for match in alias_matches:
        start, end, _alias, game = match
        if any(
            other[0] <= start and end <= other[1]
            and other[1] - other[0] > end - start
            and other[3].get("game_id") != game.get("game_id")
            for other in alias_matches
        ):
            continue
        filtered.append(match)

    best_by_game: dict[str, tuple[int, str, dict]] = {}
    for _start, _end, alias, game in filtered:
        game_id = game.get("game_id")
        if not game_id:
            continue
        alias_length = len(normalize_text(alias))
        previous = best_by_game.get(game_id)
        if previous is None or alias_length > previous[0]:
            best_by_game[game_id] = (alias_length, alias, game)

    candidates = [
        GameCandidate(
            game_id=game_id,
            game_name=game.get("game_name", game_id),
            matched_alias=alias,
            confidence=0.96 if len(normalize_text(alias).split()) > 1 else 0.88,
        )
        for game_id, (_length, alias, game) in best_by_game.items()
    ]
    return sorted(candidates, key=lambda item: (-item.confidence, item.game_name.casefold()))


_INTENT_PATTERNS: list[tuple[QueryIntent, tuple[str, ...], float]] = [
    ("compare_rules", ("so sanh", "khac nhau", "diem khac", "compare", "difference between", "differences between"), 0.92),
    ("setup", ("cach setup", "thiet lap", "chuan bi ban choi", "setup", "set up", "prepare the game"), 0.91),
    ("strategy", ("chien thuat", "meo choi", "nen choi", "strategy", "tips", "best way to win"), 0.86),
    ("game_overview", ("gioi thieu", "tong quan", "game nay choi the nao", "what is this game", "overview"), 0.82),
    ("dispute", ("tranh cai", "tinh huong", "co duoc phep", "duoc phep khong", "luat co cho phep", "neu", "trong truong hop", "what happens if", "what if", "is it legal", "allowed to", "may i", "can i", "we disagree", "rules dispute"), 0.78),
]

_PHASE_PATTERNS: list[tuple[PlayPhase, tuple[str, ...]]] = [
    ("setup", ("setup", "set up", "thiet lap", "chuan bi")),
    ("opening", ("dau game", "dau van", "opening", "first round", "round 1")),
    ("turn", ("luot", "turn", "next player", "nguoi choi tiep theo")),
    ("action", ("hanh dong", "action", "play a card", "danh bai", "dat quan", "place a worker")),
    ("combat", ("chien dau", "combat", "attack", "tan cong", "defend", "phong thu")),
    ("scoring", ("tinh diem", "scoring", "score", "diem so", "points")),
    ("endgame", ("ket thuc game", "cuoi game", "end game", "endgame", "game ends", "final round")),
    ("cleanup", ("don ban", "cleanup", "discard", "bo bai", "reset")),
]


def _hint(query: str, patterns: tuple[str, ...]) -> str | None:
    normalized = normalize_text(query)
    if "edition" in patterns:
        ordinal = re.search(r"\b(\d+(?:st|nd|rd|th) edition)\b", normalized)
        if ordinal:
            return ordinal.group(1)
    if "expansion" in patterns:
        expansion = re.search(r"\b(?:expansion|ban mo rong)\s+([\w'-]+(?:\s+[\w'-]+)?)", normalized)
        return expansion.group(1).strip() if expansion else None
    for pattern in patterns:
        normalized_pattern = normalize_text(pattern)
        match = re.search(rf"(?<!\w){re.escape(normalized_pattern)}\s+([\w'-]+(?:\s+[\w'-]+)?)", normalized)
        if match:
            return match.group(1).strip()
    return None


def classify_query(query: str, catalog: Iterable[dict] | None = None) -> QueryClassification:
    """Classify intent, likely game, phase and explicit edition/expansion hints."""
    if not query or not query.strip():
        raise ValueError("query must contain non-whitespace text")

    normalized = normalize_text(query)
    intent: QueryIntent = "rule_lookup" if "?" in query or any(
        phrase in normalized.split() for phrase in ("what", "how", "when", "where", "why", "which", "can", "does", "is", "are", "co", "the", "nao", "khi")
    ) else "unknown"
    confidence = 0.55 if intent == "rule_lookup" else 0.35
    for candidate_intent, phrases, candidate_confidence in _INTENT_PATTERNS:
        if any(_contains(normalized, phrase) for phrase in phrases):
            intent, confidence = candidate_intent, candidate_confidence
            break

    phase: PlayPhase = "unknown"
    for candidate_phase, phrases in _PHASE_PATTERNS:
        if any(_contains(normalized, phrase) for phrase in phrases):
            phase = candidate_phase
            break

    games = _game_candidates(query, _read_catalog(catalog))
    edition_hint = _hint(query, ("edition", "version", "phien ban", "an ban"))
    expansion_hint = _hint(query, ("expansion", "ban mo rong"))
    clarification = []
    if not games:
        clarification.append("game")
    elif len(games) > 1:
        clarification.append("which game(s) the question refers to")
    if intent in {"compare_rules", "dispute"} and not edition_hint:
        clarification.append("edition if editions may differ")

    return QueryClassification(
        original_query=query.strip(),
        intent=intent,
        intent_confidence=confidence,
        play_phase=phase,
        game_candidates=games,
        edition_hint=edition_hint,
        expansion_hint=expansion_hint,
        needs_clarification=clarification,
        search_language=DEFAULT_SEARCH_LANGUAGE,
    )
