"""Service layer wrapping boardgame_rag with shared, reusable resources."""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from boardgame_rag.config import (
    CHUNKS_PATH,
    FEEDBACK_LOG_PATH,
    GAMES_METADATA_PATH,
    QDRANT_URL,
    QUERY_REWRITE_MODEL,
    SESSIONS_DB_PATH,
)
from boardgame_rag.context import ContextAssembler
from boardgame_rag.generation import LocalAnswerAdapter, generate_answer
from boardgame_rag.query import classify_query, normalize_and_translate_query
from boardgame_rag.retrieval import ChunkStore, Retriever, adaptive_retrieve

from .guardrails import redact_pii
from .schemas import ChatRequest, FeedbackRequest, GameInfo
from .session import SessionStore


def load_games_metadata(path: Path = GAMES_METADATA_PATH) -> list[GameInfo]:
    """Load game catalog metadata from JSONL."""
    if not path.is_file():
        return []
    games: list[GameInfo] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        if not isinstance(raw, dict) or not raw.get("game_id"):
            continue
        games.append(
            GameInfo(
                game_id=str(raw["game_id"]),
                game_name=str(raw.get("game_name") or raw["game_id"]),
                year=raw.get("year") if isinstance(raw.get("year"), int) else None,
                players=raw.get("players"),
                playing_time=raw.get("playing_time"),
                difficulty=raw.get("difficulty"),
                alternate_names=[
                    str(name) for name in (raw.get("alternate_names") or []) if name
                ],
            )
        )
    games.sort(key=lambda g: g.game_name.casefold())
    return games


class BoardGameRAGService:
    """Holds shared retrieval, context, and local LLM instances for the API."""

    def __init__(
        self,
        *,
        games_path: Path = GAMES_METADATA_PATH,
        chunks_path: Path = CHUNKS_PATH,
        feedback_path: Path = FEEDBACK_LOG_PATH,
        sessions_db_path: Path = SESSIONS_DB_PATH,
        session_store: SessionStore | None = None,
        retriever: Retriever | None = None,
        assembler: ContextAssembler | None = None,
        chunk_store: ChunkStore | None = None,
        llm_adapter: Any | None = None,
    ) -> None:
        self.games_path = games_path
        self.chunks_path = chunks_path
        self.feedback_path = feedback_path
        self.session_store = session_store or SessionStore(sessions_db_path)

        self._games: list[GameInfo] | None = None
        self._chunk_store = chunk_store
        self._retriever = retriever
        self._assembler = assembler
        # Share a single loaded GGUF adapter for both query rewrite and answer generation
        # so 8 GB GPUs do not load the same weights twice.
        self._llm_adapter = llm_adapter
        self._lock = threading.Lock()
        self._llm_lock = threading.Lock()

    def get_games(self) -> list[GameInfo]:
        if self._games is None:
            self._games = load_games_metadata(self.games_path)
        return self._games

    def _get_chunk_store(self) -> ChunkStore:
        if self._chunk_store is None:
            with self._lock:
                if self._chunk_store is None:
                    self._chunk_store = ChunkStore(self.chunks_path)
        return self._chunk_store

    def _get_retriever(self) -> Retriever:
        if self._retriever is None:
            with self._lock:
                if self._retriever is None:
                    self._retriever = Retriever(chunks=self._get_chunk_store())
        return self._retriever

    def _get_assembler(self) -> ContextAssembler:
        if self._assembler is None:
            with self._lock:
                if self._assembler is None:
                    self._assembler = ContextAssembler(chunk_store=self._get_chunk_store())
        return self._assembler

    def _get_llm_adapter(self) -> Any:
        if self._llm_adapter is None:
            with self._lock:
                if self._llm_adapter is None:
                    self._llm_adapter = LocalAnswerAdapter()
        return self._llm_adapter

    def preload(self, *, load_llm: bool = False) -> None:
        """Warm up catalog/retriever and optionally load the GGUF model."""
        self.get_games()
        if self.chunks_path.is_file():
            self._get_chunk_store().get_all()
        if load_llm:
            self._get_llm_adapter()

    def check_health(self) -> dict[str, Any]:
        qdrant_ok = False
        error: str | None = None
        try:
            from qdrant_client import QdrantClient

            client = QdrantClient(url=QDRANT_URL, timeout=3)
            client.get_collections()
            qdrant_ok = True
        except Exception as exc:
            error = f"Qdrant unreachable: {exc}"

        games_count = len(self.get_games())
        chunks_ok = self.chunks_path.is_file()
        return {
            "status": "ok" if (qdrant_ok and chunks_ok) else "degraded",
            "qdrant_connected": qdrant_ok,
            "games_loaded": games_count,
            "chunks_available": chunks_ok,
            "llm_loaded": self._llm_adapter is not None,
            "model_name": QUERY_REWRITE_MODEL,
            "error": error,
        }

    def get_source(self, chunk_id: str) -> dict[str, Any] | None:
        store = self._get_chunk_store()
        try:
            records = store.get_many([chunk_id])
        except KeyError:
            return None
        return records[0] if records else None

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        session = self.session_store.get_session(session_id)
        if session is None:
            return None
        messages = self.session_store.get_history(
            session_id,
            game_id=session.get("game_id"),
            edition_id=session.get("edition_id"),
        )
        return {**session, "messages": messages}

    def delete_session(self, session_id: str) -> bool:
        return self.session_store.delete_session(session_id)

    def iter_answer_events(self, request: ChatRequest) -> Iterator[tuple[str, dict[str, Any]]]:
        """Yield ``(event_name, payload)`` pairs for step-by-step streaming and sync calls."""
        request_id = str(uuid.uuid4())
        started = time.perf_counter()

        yield (
            "step",
            {"step": "classify", "status": "running", "label": "Phân loại câu hỏi & phạm vi game"},
        )
        classification = classify_query(request.question)
        session = self.session_store.ensure_session(
            request.session_id,
            game_id=request.game_id or classification.game_id,
            edition_id=request.edition_id or classification.edition_hint,
            expansion_id=request.expansion_id or classification.expansion_hint,
        )
        session_id = str(session["session_id"])

        prev_game_id = session.get("game_id")
        prev_edition_id = session.get("edition_id")
        prev_expansion_id = session.get("expansion_id")

        # Inherit game/edition from session only for compatible follow-ups;
        # never carry edition/expansion across different games or editions.
        game_id = request.game_id or classification.game_id or prev_game_id
        same_game = (game_id or "") == (prev_game_id or "")
        edition_id = (
            request.edition_id
            or classification.edition_hint
            or (prev_edition_id if same_game else None)
        )
        same_edition = same_game and (edition_id or "") == (prev_edition_id or "")
        expansion_id = (
            request.expansion_id
            or classification.expansion_hint
            or (prev_expansion_id if same_edition else None)
        )

        # Sliding window strictly filtered to the active (game_id, edition_id).
        history = self.session_store.get_history(
            session_id,
            game_id=game_id,
            edition_id=edition_id,
        )
        yield (
            "step",
            {
                "step": "classify",
                "status": "done",
                "label": "Phân loại câu hỏi & phạm vi game",
                "detail": f"game={game_id or 'auto'}",
            },
        )

        llm = self._get_llm_adapter()
        timings_ms: dict[str, float] = {}

        # Lock ONLY around LLM inference calls, never during retrieval/context assembly.
        t0 = time.perf_counter()
        if request.use_rewrite:
            yield (
                "step",
                {"step": "rewrite", "status": "running", "label": "Chuẩn hóa & dịch câu hỏi (LLM)"},
            )
            with self._llm_lock:
                rewrite = normalize_and_translate_query(
                    request.question,
                    llm,
                    classification,
                )
            search_query = rewrite.translated_query
            keyword_query = " ".join(rewrite.preserved_terms)
            answer_query = rewrite.normalized_query
            rewrite_dict = rewrite.to_dict()
        else:
            search_query = request.question
            keyword_query = ""
            answer_query = request.question
            rewrite_dict = None
        timings_ms["rewrite_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        if request.use_rewrite:
            yield (
                "step",
                {
                    "step": "rewrite",
                    "status": "done",
                    "label": "Chuẩn hóa & dịch câu hỏi (LLM)",
                    "elapsed_ms": timings_ms["rewrite_ms"],
                },
            )

        yield (
            "step",
            {"step": "retrieve", "status": "running", "label": "Truy hồi luật (Hybrid + Adaptive)"},
        )
        t1 = time.perf_counter()
        hits, adaptive_meta = adaptive_retrieve(
            self._get_retriever(),
            search_query,
            limit=request.limit,
            game_id=game_id,
            edition_id=edition_id,
            expansion_id=expansion_id,
            keyword_query=keyword_query,
            rerank=request.rerank,
            base_game_only=not expansion_id,
        )
        timings_ms["retrieve_ms"] = round((time.perf_counter() - t1) * 1000, 1)
        retrieve_detail = f"{len(hits)} chunks"
        if adaptive_meta.get("triggered"):
            retrieve_detail += f" (adaptive: {adaptive_meta.get('reason')})"
        yield (
            "step",
            {
                "step": "retrieve",
                "status": "done",
                "label": "Truy hồi luật (Hybrid + Adaptive)",
                "elapsed_ms": timings_ms["retrieve_ms"],
                "detail": retrieve_detail,
            },
        )

        yield (
            "step",
            {"step": "context", "status": "running", "label": "Khử trùng lặp & dựng context"},
        )
        t2 = time.perf_counter()
        relaxed = bool(adaptive_meta.get("relaxed_filters"))
        context = self._get_assembler().build(
            hits,
            game_id=game_id,
            edition_id=None if relaxed else edition_id,
            expansion_id=None if relaxed else expansion_id,
            base_game_only=False if relaxed else (not expansion_id),
        )
        timings_ms["context_ms"] = round((time.perf_counter() - t2) * 1000, 1)
        yield (
            "step",
            {
                "step": "context",
                "status": "done",
                "label": "Khử trùng lặp & dựng context",
                "elapsed_ms": timings_ms["context_ms"],
                "detail": f"{len(context.get('sources', []))} nguồn",
            },
        )

        yield (
            "step",
            {"step": "generate", "status": "running", "label": "Sinh câu trả lời có trích dẫn (LLM)"},
        )
        t3 = time.perf_counter()
        with self._llm_lock:
            answer = generate_answer(
                answer_query,
                context,
                llm,
                language=request.language,
                conversation_history=history or None,
            )
        timings_ms["generate_ms"] = round((time.perf_counter() - t3) * 1000, 1)
        yield (
            "step",
            {
                "step": "generate",
                "status": "done",
                "label": "Sinh câu trả lời có trích dẫn (LLM)",
                "elapsed_ms": timings_ms["generate_ms"],
            },
        )

        self.session_store.append_turn(
            session_id,
            user_message=request.question,
            assistant_message=answer.answer,
            game_id=game_id,
            edition_id=edition_id,
            expansion_id=expansion_id,
        )

        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        result = {
            "request_id": request_id,
            "session_id": session_id,
            "latency_ms": latency_ms,
            "timings_ms": timings_ms,
            "answer": answer.to_dict(),
            "sources": context.get("sources", []),
            "warnings": context.get("warnings", []),
            "classification": {
                **classification.to_dict(),
                "effective_game_id": game_id,
                "effective_edition_id": edition_id,
                "effective_expansion_id": expansion_id,
                "history_messages_used": len(history),
            },
            "query_rewrite": rewrite_dict,
            "adaptive_rag": adaptive_meta,
        }
        yield ("result", result)

    def answer_question(self, request: ChatRequest) -> dict[str, Any]:
        final_result: dict[str, Any] | None = None
        for event_name, payload in self.iter_answer_events(request):
            if event_name == "result":
                final_result = payload
        if final_result is None:
            raise RuntimeError("RAG pipeline did not produce a final result.")
        return final_result

    def save_feedback(self, request: FeedbackRequest) -> str:
        feedback_id = str(uuid.uuid4())
        entry = {
            "feedback_id": feedback_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "request_id": request.request_id,
            "question": redact_pii(request.question),
            "answer": redact_pii(request.answer),
            "rating": request.rating,
            "comment": redact_pii(request.comment),
            "game_id": request.game_id,
        }
        self.feedback_path.parent.mkdir(parents=True, exist_ok=True)
        with self.feedback_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return feedback_id
