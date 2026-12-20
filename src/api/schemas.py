"""Pydantic request and response schemas for the API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    qdrant_connected: bool
    games_loaded: int
    chunks_available: bool
    llm_loaded: bool
    model_name: str
    error: str | None = None


class GameInfo(BaseModel):
    game_id: str
    game_name: str
    year: int | None = None
    players: str | None = None
    playing_time: str | None = None
    difficulty: str | None = None
    alternate_names: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=128)
    game_id: str | None = None
    edition_id: str | None = None
    expansion_id: str | None = None
    language: Literal["vi", "en"] = "vi"
    limit: int = Field(default=5, ge=1, le=15)
    rerank: bool = True
    use_rewrite: bool = True


class AnswerPayload(BaseModel):
    status: Literal["answered", "insufficient_evidence", "needs_clarification"]
    answer_basis: Literal[
        "direct_rule",
        "source_interpretation",
        "house_rule_suggestion",
        "insufficient_evidence",
    ]
    answer: str
    claims: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    clarification_question: str | None = None
    model_name: str | None = None


class SourceItem(BaseModel):
    source_id: str
    chunk_id: str
    doc_id: str | None = None
    game_id: str | None = None
    title: str | None = None
    heading_path: str | list[str] | None = None
    source_url: str | None = None
    source_name: str | None = None
    source_tier: str | None = None
    rights_status: str | None = None
    edition: str | None = None
    expansion_id: str | None = None
    retrieval_score: float | None = None
    rerank_score: float | None = None
    is_neighbor: bool = False
    text: str | None = None


class ChatResponse(BaseModel):
    request_id: str
    session_id: str | None = None
    latency_ms: float
    timings_ms: dict[str, float] = Field(default_factory=dict)
    answer: AnswerPayload
    sources: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    classification: dict[str, Any] = Field(default_factory=dict)
    query_rewrite: dict[str, Any] | None = None
    adaptive_rag: dict[str, Any] | None = None


class SessionDetailResponse(BaseModel):
    session_id: str
    game_id: str | None = None
    edition_id: str | None = None
    expansion_id: str | None = None
    created_at: str
    updated_at: str
    messages: list[dict[str, Any]] = Field(default_factory=list)


class ChunkSourceDetail(BaseModel):
    chunk_id: str
    doc_id: str | None = None
    game_id: str | None = None
    game_name: str | None = None
    title: str | None = None
    heading_path: str | list[str] | None = None
    source_url: str | None = None
    source_name: str | None = None
    source_tier: str | None = None
    rights_status: str | None = None
    edition: str | None = None
    expansion_id: str | None = None
    text: str = ""
    markdown_content: str | None = None


class FeedbackRequest(BaseModel):
    request_id: str | None = None
    question: str = Field(..., min_length=1, max_length=2000)
    answer: str = Field(..., min_length=1, max_length=8000)
    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=1000)
    game_id: str | None = None


class FeedbackResponse(BaseModel):
    status: Literal["saved"]
    feedback_id: str
