"""Offline unit and API tests for P1 features:
- Multi-turn SQLite sessions with edition-safe sliding window
- Narrowed _llm_lock in BoardGameRAGService (retrieval runs outside lock)
- Context edge reordering and few-shot prompt integration
- Basic guardrails: rate limiting, PII redaction, structured request logs
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.app import create_app
from api.guardrails import SlidingWindowRateLimiter, redact_pii
from api.schemas import ChatRequest, FeedbackRequest
from api.service import BoardGameRAGService
from api.session import SessionStore
from boardgame_rag.context import reorder_context_blocks
from boardgame_rag.generation.generator import ANSWER_SYSTEM_PROMPT, build_answer_prompt


class _FakeChunkStore:
    def get_many(self, chunk_ids: list[str]) -> list[dict]:
        return []

    def get_all(self) -> list[dict]:
        return []

    def get_neighbors(self, chunk_id: str, window: int = 1) -> list[dict]:
        return []


class _LockCheckingRetriever:
    def __init__(self, service_ref: dict[str, BoardGameRAGService]) -> None:
        self._service_ref = service_ref
        self.lock_was_held_during_retrieve: bool | None = None

    def retrieve(self, query: str, **kwargs) -> list[dict]:
        svc = self._service_ref["svc"]
        # If _llm_lock is NOT held by this call path, acquire(blocking=False) succeeds.
        acquired = svc._llm_lock.acquire(blocking=False)
        self.lock_was_held_during_retrieve = not acquired
        if acquired:
            svc._llm_lock.release()
        return [
            {
                "chunk_id": "catan__base::sec1::chunk0",
                "doc_id": "catan__base",
                "game_id": kwargs.get("game_id") or "catan",
                "title": "Catan Base Rules",
                "source_tier": "secondary_reference",
                "edition_id": kwargs.get("edition_id"),
                "doc_type": "base_rules",
                "text": "A road may not pass through an opponent settlement.",
                "markdown_content": "A road may not pass through an opponent settlement.",
                "retrieval_score": 0.9,
            }
        ]


class _CapturingLLMAdapter:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def generate(self, **kwargs) -> str:
        self.calls.append(kwargs)
        return json.dumps(
            {
                "status": "answered",
                "answer_basis": "direct_rule",
                "answer": "Không, bạn không thể xây đường xuyên qua khu định cư đối thủ [S1].",
                "claims": ["Đường không thể đi xuyên qua settlement đối thủ [S1]."],
                "citations": ["S1"],
                "caveats": [],
                "clarification_question": None,
            },
            ensure_ascii=False,
        )


def test_session_store_edition_isolation_and_sliding_window(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.db", default_window=4)
    session = store.ensure_session("s-1", game_id="catan", edition_id="4th")
    assert session["session_id"] == "s-1"

    store.append_turn(
        "s-1",
        user_message="Q1-4th",
        assistant_message="A1-4th",
        game_id="catan",
        edition_id="4th",
    )
    store.append_turn(
        "s-1",
        user_message="Q2-4th",
        assistant_message="A2-4th",
        game_id="catan",
        edition_id="4th",
    )
    store.append_turn(
        "s-1",
        user_message="Q3-4th",
        assistant_message="A3-4th",
        game_id="catan",
        edition_id="4th",
    )
    # Different edition in the same session must never mix into 4th edition history.
    store.append_turn(
        "s-1",
        user_message="Q1-5th",
        assistant_message="A1-5th",
        game_id="catan",
        edition_id="5th",
    )

    hist_4th = store.get_history("s-1", game_id="catan", edition_id="4th")
    assert len(hist_4th) == 4
    assert [m["content"] for m in hist_4th] == ["Q2-4th", "A2-4th", "Q3-4th", "A3-4th"]

    hist_5th = store.get_history("s-1", game_id="catan", edition_id="5th")
    assert [m["content"] for m in hist_5th] == ["Q1-5th", "A1-5th"]

    assert store.delete_session("s-1") is True
    assert store.get_session("s-1") is None


def test_narrowed_llm_lock_and_multiturn_service(tmp_path: Path) -> None:
    svc_ref: dict[str, BoardGameRAGService] = {}
    retriever = _LockCheckingRetriever(svc_ref)
    llm = _CapturingLLMAdapter()
    games_path = tmp_path / "games.jsonl"
    games_path.write_text(
        json.dumps({"game_id": "catan", "game_name": "Catan", "year": 1995, "alternate_names": []}) + "\n",
        encoding="utf-8",
    )
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("", encoding="utf-8")

    service = BoardGameRAGService(
        games_path=games_path,
        chunks_path=chunks_path,
        feedback_path=tmp_path / "feedback.jsonl",
        sessions_db_path=tmp_path / "sessions.db",
        chunk_store=_FakeChunkStore(),
        retriever=retriever,
        llm_adapter=llm,
    )
    svc_ref["svc"] = service

    first = service.answer_question(
        ChatRequest(
            question="Can I build a road through an opponent settlement?",
            game_id="catan",
            edition_id="5th",
            use_rewrite=False,
        )
    )
    assert retriever.lock_was_held_during_retrieve is False
    sid = first["session_id"]
    assert sid is not None
    assert first["classification"]["history_messages_used"] == 0

    # Follow-up omits game_id/edition_id -> inherits from session & receives prior turn.
    second = service.answer_question(
        ChatRequest(
            question="What about my own settlement?",
            session_id=sid,
            use_rewrite=False,
        )
    )
    assert second["classification"]["effective_game_id"] == "catan"
    assert second["classification"]["effective_edition_id"] == "5th"
    assert second["classification"]["history_messages_used"] == 2
    assert "conversation_history" in llm.calls[-1]["user_prompt"]

    # Switching edition isolates history cleanly.
    third = service.answer_question(
        ChatRequest(
            question="What about in 4th edition?",
            session_id=sid,
            edition_id="4th",
            use_rewrite=False,
        )
    )
    assert third["classification"]["effective_edition_id"] == "4th"
    assert third["classification"]["history_messages_used"] == 0


def test_context_edge_reordering_and_few_shot_prompt() -> None:
    blocks = ["B0", "B1", "B2", "B3", "B4"]
    assert reorder_context_blocks(blocks, strategy="relevance") == blocks
    assert reorder_context_blocks(blocks, strategy="edges") == ["B0", "B2", "B4", "B3", "B1"]
    assert reorder_context_blocks(["B0", "B1"], strategy="edges") == ["B0", "B1"]

    assert "Few-Shot Exemplars" in ANSWER_SYSTEM_PROMPT
    assert "insufficient_evidence" in ANSWER_SYSTEM_PROMPT
    prompt = build_answer_prompt(
        "Follow-up?",
        {"context_text": "[S1] rule text", "sources": [], "warnings": []},
        conversation_history=[{"role": "user", "content": "Previous Q"}],
    )
    assert "conversation_history" in prompt


def test_pii_redaction_rate_limit_and_session_endpoints(tmp_path: Path) -> None:
    raw = "Liên hệ test@example.com hoặc 0901234567 từ 192.168.1.5, token sk-1234567890abcdef1234"
    redacted = redact_pii(raw)
    assert redacted is not None
    assert "test@example.com" not in redacted
    assert "0901234567" not in redacted
    assert "192.168.1.5" not in redacted
    assert "sk-1234567890abcdef1234" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_IP]" in redacted
    assert "[REDACTED_SECRET]" in redacted

    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    assert limiter.allow("client-a", now=10.0) == (True, 0)
    assert limiter.allow("client-a", now=11.0) == (True, 0)
    allowed, retry_after = limiter.allow("client-a", now=12.0)
    assert allowed is False
    assert retry_after >= 1

    games_path = tmp_path / "games.jsonl"
    games_path.write_text("", encoding="utf-8")
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("", encoding="utf-8")
    feedback_path = tmp_path / "feedback.jsonl"

    service = BoardGameRAGService(
        games_path=games_path,
        chunks_path=chunks_path,
        feedback_path=feedback_path,
        sessions_db_path=tmp_path / "sessions.db",
        chunk_store=_FakeChunkStore(),
        llm_adapter=_CapturingLLMAdapter(),
    )
    service.session_store.ensure_session("sess-xyz", game_id="catan", edition_id="5th")
    service.session_store.append_turn(
        "sess-xyz",
        user_message="Hi",
        assistant_message="Hello",
        game_id="catan",
        edition_id="5th",
    )

    client = TestClient(create_app(service, rate_limiter=SlidingWindowRateLimiter(max_requests=1, window_seconds=60)))

    sess_res = client.get("/sessions/sess-xyz")
    assert sess_res.status_code == 200
    assert sess_res.headers.get("X-Request-ID")
    assert len(sess_res.json()["messages"]) == 2

    fb1 = client.post(
        "/feedback",
        json=FeedbackRequest(
            question="Email me at user@domain.com",
            answer="Ok",
            rating="up",
            comment="Call +84 912 345 678",
        ).model_dump(),
    )
    assert fb1.status_code == 200
    saved = json.loads(feedback_path.read_text(encoding="utf-8").strip())
    assert "user@domain.com" not in saved["question"]
    assert "912 345 678" not in saved["comment"]

    # Second feedback hits rate limit (max_requests=1).
    fb2 = client.post(
        "/feedback",
        json=FeedbackRequest(question="Again", answer="Ok", rating="down").model_dump(),
    )
    assert fb2.status_code == 429
    assert "Retry-After" in fb2.headers

    del_res = client.delete("/sessions/sess-xyz")
    assert del_res.status_code == 200
    assert client.get("/sessions/sess-xyz").status_code == 404
