"""Public data contracts for deterministic query classification."""

from dataclasses import asdict, dataclass, field
from typing import Literal

from ..config import DEFAULT_SEARCH_LANGUAGE


QueryIntent = Literal[
    "rule_lookup",
    "compare_rules",
    "setup",
    "dispute",
    "strategy",
    "game_overview",
    "unknown",
]
PlayPhase = Literal[
    "setup",
    "opening",
    "turn",
    "action",
    "combat",
    "scoring",
    "endgame",
    "cleanup",
    "unknown",
]


@dataclass(frozen=True)
class GameCandidate:
    game_id: str
    game_name: str
    matched_alias: str
    confidence: float


@dataclass(frozen=True)
class QueryClassification:
    original_query: str
    intent: QueryIntent
    intent_confidence: float
    play_phase: PlayPhase
    game_candidates: list[GameCandidate] = field(default_factory=list)
    edition_hint: str | None = None
    expansion_hint: str | None = None
    needs_clarification: list[str] = field(default_factory=list)
    search_language: str = DEFAULT_SEARCH_LANGUAGE

    @property
    def game_id(self) -> str | None:
        return self.game_candidates[0].game_id if len(self.game_candidates) == 1 else None

    def to_dict(self) -> dict:
        result = asdict(self)
        result["game_id"] = self.game_id
        return result


@dataclass(frozen=True)
class QueryRewriteResult:
    original_query: str
    normalized_query: str
    translated_query: str
    source_language: str
    target_language: str
    preserved_terms: list[str] = field(default_factory=list)
    ambiguous_terms: list[str] = field(default_factory=list)
    model_name: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)
