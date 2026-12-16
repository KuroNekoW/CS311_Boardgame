"""Validated answer-generation result contract."""

from dataclasses import asdict, dataclass, field
from typing import Literal


AnswerStatus = Literal["answered", "insufficient_evidence", "needs_clarification"]
AnswerBasis = Literal["direct_rule", "source_interpretation", "house_rule_suggestion", "insufficient_evidence"]


@dataclass(frozen=True)
class GeneratedAnswer:
    status: AnswerStatus
    answer_basis: AnswerBasis
    answer: str
    claims: list[str] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    clarification_question: str | None = None
    model_name: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)
