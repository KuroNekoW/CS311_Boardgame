"""Offline unit and API tests for P2 features:
- Adaptive / Corrective RAG (1-round fallback & multi-step dispute subqueries)
- SSE streaming endpoint POST /chat/stream with step-by-step progress events
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.app import create_app
from api.service import BoardGameRAGService
from boardgame_rag.retrieval import adaptive_retrieve, split_dispute_subqueries


class _StubRetriever:
    def __init__(self, responses: list[list[dict]]) -> None:
        self._responses = responses
        self.calls: list[dict] = []

    def retrieve(self, query: str, **kwargs) -> list[dict]:
        self.calls.append({"query": query, **kwargs})
        idx = min(len(self.calls) - 1, len(self._responses) - 1)
        return self._responses[idx]


class _FakeChunkStore:
    def get_many(self, chunk_ids: list[str]) -> list[dict]:
        return []

    def get_all(self) -> list[dict]:
        return []

    def get_neighbors(self, chunk_id: str, window: int = 1) -> list[dict]:
        return []


class _FakeLLMAdapter:
    def generate(self, **kwargs) -> str:
        return json.dumps(
            {
                "status": "answered",
                "answer_basis": "direct_rule",
                "answer": "Không, bạn không thể xây đường xuyên qua settlement đối thủ [S1].",
                "claims": ["Đường không thể đi xuyên qua settlement đối thủ [S1]."],
                "citations": ["S1"],
                "caveats": [],
                "clarification_question": None,
            },
            ensure_ascii=False,
        )


def test_split_dispute_subqueries() -> None:
    single = split_dispute_subqueries("Can I build a road through an opponent settlement?")
    assert len(single) == 1

    multi_en = split_dispute_subqueries(
        "Can I play an Action card when I have zero actions left? And then can I draw two cards?"
    )
    assert len(multi_en) == 2

    multi_vi = split_dispute_subqueries(
        "Tôi có được giữ quá 7 lá khi bị cướp không đồng thời có được giao dịch trước khi đổ xúc xắc không?"
    )
    assert len(multi_vi) == 2


def test_adaptive_retrieve_high_score_skips_fallback() -> None:
    retriever = _StubRetriever(
        [[{"chunk_id": "c1", "rerank_score": 2.5, "retrieval_score": 0.9}]]
    )
    hits, meta = adaptive_retrieve(
        retriever,
        "Can I build a road through an opponent settlement?",
        limit=5,
        rerank_threshold=0.0,
    )
    assert len(retriever.calls) == 1
    assert meta["triggered"] is False
    assert meta["rounds"] == 1
    assert hits[0]["chunk_id"] == "c1"


def test_adaptive_retrieve_low_rerank_triggers_single_fallback() -> None:
    retriever = _StubRetriever(
        [
            [{"chunk_id": "c_weak", "rerank_score": -1.2, "retrieval_score": 0.3}],
            [{"chunk_id": "c_strong", "rerank_score": 1.8, "retrieval_score": 0.85}],
        ]
    )
    hits, meta = adaptive_retrieve(
        retriever,
        "Can I trade resources during another player turn?",
        limit=5,
        keyword_query="trade resources",
        rerank_threshold=0.0,
    )
    assert len(retriever.calls) == 2
    assert meta["triggered"] is True
    assert meta["reason"] == "low_rerank_score"
    assert meta["rounds"] == 2
    assert hits[0]["chunk_id"] == "c_strong"
    assert meta["final_top_score"] == 1.8


def test_adaptive_retrieve_multistep_dispute_merges_subqueries() -> None:
    retriever = _StubRetriever(
        [
            [{"chunk_id": "c0", "rerank_score": 0.8, "retrieval_score": 0.6}],
            [{"chunk_id": "c1", "rerank_score": 1.5, "retrieval_score": 0.7}],
            [{"chunk_id": "c2", "rerank_score": 1.2, "retrieval_score": 0.65}],
        ]
    )
    hits, meta = adaptive_retrieve(
        retriever,
        "Can I play an Action card with zero actions? And then can I draw extra cards from the deck?",
        limit=5,
        rerank_threshold=0.0,
    )
    assert len(retriever.calls) == 3  # 1 initial + 2 subqueries in 1 adaptive round
    assert meta["triggered"] is True
    assert meta["reason"] == "multi_step_dispute"
    assert meta["rounds"] == 2
    assert [h["chunk_id"] for h in hits] == ["c1", "c2", "c0"]


def test_chat_stream_sse_endpoint(tmp_path: Path) -> None:
    games_path = tmp_path / "games.jsonl"
    games_path.write_text(
        json.dumps({"game_id": "catan", "game_name": "Catan", "year": 1995, "alternate_names": []}) + "\n",
        encoding="utf-8",
    )
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("", encoding="utf-8")

    retriever = _StubRetriever(
        [
            [
                {
                    "chunk_id": "catan__base::sec1::chunk0",
                    "doc_id": "catan__base",
                    "game_id": "catan",
                    "title": "Catan Base Rules",
                    "source_tier": "secondary_reference",
                    "doc_type": "base_rules",
                    "text": "A road may not pass through an opponent settlement.",
                    "markdown_content": "A road may not pass through an opponent settlement.",
                    "retrieval_score": 0.9,
                    "rerank_score": 2.1,
                }
            ]
        ]
    )
    service = BoardGameRAGService(
        games_path=games_path,
        chunks_path=chunks_path,
        feedback_path=tmp_path / "feedback.jsonl",
        sessions_db_path=tmp_path / "sessions.db",
        chunk_store=_FakeChunkStore(),
        retriever=retriever,
        llm_adapter=_FakeLLMAdapter(),
    )
    client = TestClient(create_app(service))

    with client.stream(
        "POST",
        "/chat/stream",
        json={
            "question": "Can I build a road through an opponent settlement?",
            "game_id": "catan",
            "use_rewrite": False,
        },
    ) as res:
        assert res.status_code == 200
        assert "text/event-stream" in res.headers["content-type"]
        raw_body = "".join(res.iter_text())

    events: list[tuple[str, dict]] = []
    for block in raw_body.strip().split("\n\n"):
        event_name = ""
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_line = line[5:].strip()
        if event_name:
            events.append((event_name, json.loads(data_line)))

    names = [e[0] for e in events]
    assert "step" in names
    assert "result" in names
    assert names[-1] == "done"

    result_payload = next(payload for name, payload in events if name == "result")
    assert result_payload["session_id"] is not None
    assert result_payload["adaptive_rag"]["rounds"] == 1
    assert result_payload["answer"]["citations"] == ["S1"]
