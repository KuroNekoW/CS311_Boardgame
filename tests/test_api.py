"""Offline tests for the FastAPI backend."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.app import create_app
from api.schemas import ChatRequest, FeedbackRequest
from api.service import BoardGameRAGService
from boardgame_rag.generation.models import GeneratedAnswer


class _FakeChunkStore:
    def __init__(self, records: dict[str, dict]) -> None:
        self._records = records

    def get_many(self, chunk_ids: list[str]) -> list[dict]:
        missing = [cid for cid in chunk_ids if cid not in self._records]
        if missing:
            raise KeyError(missing[0])
        return [dict(self._records[cid]) for cid in chunk_ids]

    def get_all(self) -> list[dict]:
        return list(self._records.values())


class _FakeRetriever:
    def retrieve(self, query: str, **kwargs) -> list[dict]:
        return [
            {
                "chunk_id": "catan__base::sec1::chunk0",
                "doc_id": "catan__base",
                "game_id": kwargs.get("game_id") or "catan",
                "title": "Catan Base Rules",
                "text": "A road may not pass through an opponent settlement.",
                "retrieval_score": 0.85,
            }
        ]


class _FakeAssembler:
    def build(self, hits: list[dict], **kwargs) -> dict:
        return {
            "context_text": "[S1] A road may not pass through an opponent settlement.",
            "sources": [
                {
                    "source_id": "S1",
                    "chunk_id": hits[0]["chunk_id"],
                    "doc_id": hits[0]["doc_id"],
                    "game_id": hits[0]["game_id"],
                    "title": hits[0]["title"],
                    "source_tier": "secondary_reference",
                }
            ],
            "warnings": ["No official publisher source found."],
        }


def _make_client(tmp_path: Path) -> TestClient:
    games_path = tmp_path / "games.jsonl"
    games_path.write_text(
        json.dumps({"game_id": "catan", "game_name": "Catan", "year": 1995, "alternate_names": []}) + "\n",
        encoding="utf-8",
    )
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("", encoding="utf-8")
    feedback_path = tmp_path / "feedback.jsonl"

    service = BoardGameRAGService(
        games_path=games_path,
        chunks_path=chunks_path,
        feedback_path=feedback_path,
        chunk_store=_FakeChunkStore(
            {
                "catan__base::sec1::chunk0": {
                    "chunk_id": "catan__base::sec1::chunk0",
                    "doc_id": "catan__base",
                    "game_id": "catan",
                    "title": "Catan Base Rules",
                    "source_tier": "secondary_reference",
                    "text": "A road may not pass through an opponent settlement.",
                    "markdown_content": "A road may not pass through an opponent settlement.",
                }
            }
        ),
        retriever=_FakeRetriever(),
        assembler=_FakeAssembler(),
        llm_adapter=object(),
    )

    def fake_answer_question(request: ChatRequest) -> dict:
        answer = GeneratedAnswer(
            status="answered",
            answer_basis="direct_rule",
            answer="Không, bạn không thể xây đường xuyên qua khu định cư đối thủ [S1].",
            claims=["Đường không thể đi xuyên qua settlement đối thủ."],
            citations=["S1"],
            caveats=["Nguồn thứ cấp."],
            model_name="fake-model",
        )
        return {
            "request_id": "req-123",
            "latency_ms": 12.3,
            "answer": answer.to_dict(),
            "sources": [
                {
                    "source_id": "S1",
                    "chunk_id": "catan__base::sec1::chunk0",
                    "doc_id": "catan__base",
                    "game_id": "catan",
                    "title": "Catan Base Rules",
                    "source_tier": "secondary_reference",
                }
            ],
            "warnings": ["No official publisher source found."],
            "classification": {"effective_game_id": request.game_id or "catan"},
            "query_rewrite": None,
        }

    service.answer_question = fake_answer_question  # type: ignore[method-assign]
    return TestClient(create_app(service))


def test_games_and_source_endpoints(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    games_res = client.get("/games")
    assert games_res.status_code == 200
    assert games_res.json()[0]["game_id"] == "catan"

    src_res = client.get("/sources/catan__base::sec1::chunk0")
    assert src_res.status_code == 200
    assert "opponent settlement" in src_res.json()["text"]

    missing_res = client.get("/sources/nonexistent::chunk0")
    assert missing_res.status_code == 404


def test_chat_and_feedback_endpoints(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    chat_res = client.post(
        "/chat",
        json={"question": "Can I build a road through an opponent settlement?", "game_id": "catan"},
    )
    assert chat_res.status_code == 200
    body = chat_res.json()
    assert body["answer"]["answer_basis"] == "direct_rule"
    assert body["answer"]["citations"] == ["S1"]
    assert body["sources"][0]["source_id"] == "S1"

    fb_res = client.post(
        "/feedback",
        json=FeedbackRequest(
            request_id=body["request_id"],
            question="Can I build a road?",
            answer=body["answer"]["answer"],
            rating="up",
            game_id="catan",
        ).model_dump(),
    )
    assert fb_res.status_code == 200
    assert fb_res.json()["status"] == "saved"
    saved = (tmp_path / "feedback.jsonl").read_text(encoding="utf-8").strip()
    assert json.loads(saved)["rating"] == "up"
