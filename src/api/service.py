"""Service layer wrapping boardgame_rag with shared, reusable resources."""

from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from boardgame_rag.config import (
    CHUNKS_PATH,
    GAMES_METADATA_PATH,
    PROCESSED_DATA_DIR,
    QDRANT_URL,
    QUERY_REWRITE_MODEL,
)
from boardgame_rag.context import ContextAssembler
from boardgame_rag.generation import LocalAnswerAdapter, generate_answer
from boardgame_rag.query import classify_query, normalize_and_translate_query
from boardgame_rag.retrieval import ChunkStore, Retriever

from .schemas import ChatRequest, FeedbackRequest, GameInfo

FEEDBACK_LOG_PATH = PROCESSED_DATA_DIR / "feedback_log.jsonl"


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
        retriever: Retriever | None = None,
        assembler: ContextAssembler | None = None,
        chunk_store: ChunkStore | None = None,
        llm_adapter: Any | None = None,
    ) -> None:
        self.games_path = games_path
        self.chunks_path = chunks_path
        self.feedback_path = feedback_path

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

    def answer_question(self, request: ChatRequest) -> dict[str, Any]:
        request_id = str(uuid.uuid4())
        started = time.perf_counter()

        classification = classify_query(request.question)
        game_id = request.game_id or classification.game_id
        edition_id = request.edition_id or classification.edition_hint
        expansion_id = request.expansion_id or classification.expansion_hint

        llm = self._get_llm_adapter()
        timings_ms: dict[str, float] = {}
        with self._llm_lock:
            t0 = time.perf_counter()
            if request.use_rewrite:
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

            t1 = time.perf_counter()
            hits = self._get_retriever().retrieve(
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

            t2 = time.perf_counter()
            context = self._get_assembler().build(
                hits,
                game_id=game_id,
                edition_id=edition_id,
                expansion_id=expansion_id,
                base_game_only=not expansion_id,
            )
            timings_ms["context_ms"] = round((time.perf_counter() - t2) * 1000, 1)

            t3 = time.perf_counter()
            answer = generate_answer(
                answer_query,
                context,
                llm,
                language=request.language,
            )
            timings_ms["generate_ms"] = round((time.perf_counter() - t3) * 1000, 1)

        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return {
            "request_id": request_id,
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
            },
            "query_rewrite": rewrite_dict,
        }

    def save_feedback(self, request: FeedbackRequest) -> str:
        feedback_id = str(uuid.uuid4())
        entry = {
            "feedback_id": feedback_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            **request.model_dump(),
        }
        self.feedback_path.parent.mkdir(parents=True, exist_ok=True)
        with self.feedback_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return feedback_id
