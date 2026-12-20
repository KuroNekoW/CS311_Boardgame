"""FastAPI application factory and HTTP endpoints."""

from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .guardrails import (
    SlidingWindowRateLimiter,
    get_structured_logger,
    log_request_event,
)
from .schemas import (
    ChatRequest,
    ChatResponse,
    ChunkSourceDetail,
    FeedbackRequest,
    FeedbackResponse,
    GameInfo,
    HealthResponse,
    SessionDetailResponse,
)
from .service import BoardGameRAGService


def _allowed_origins() -> list[str]:
    raw = os.getenv("BOARDGAME_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def get_service(request: Request) -> BoardGameRAGService:
    return request.app.state.rag_service


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def create_app(
    service: BoardGameRAGService | None = None,
    *,
    rate_limiter: SlidingWindowRateLimiter | None = None,
) -> FastAPI:
    logger = get_structured_logger()
    limiter = rate_limiter or SlidingWindowRateLimiter()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if service is None:
            preload_llm = os.getenv("BOARDGAME_PRELOAD_LLM", "0") == "1"
            try:
                app.state.rag_service.preload(load_llm=preload_llm)
            except Exception:
                # Keep the server up so /health can report degraded state clearly.
                pass
        yield

    app = FastAPI(
        title="Board Game Rules RAG API",
        version="0.1.0",
        description="API for board-game rules lookup and cited dispute analysis.",
        lifespan=lifespan,
    )
    app.state.rag_service = service or BoardGameRAGService()
    app.state.rate_limiter = limiter

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_allowed_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def structured_request_logger(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()
        status_code = 500
        error_type: str | None = None
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        except Exception as exc:
            error_type = type(exc).__name__
            raise
        finally:
            log_request_event(
                logger,
                event="http_request",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                latency_ms=round((time.perf_counter() - started) * 1000, 1),
                error=error_type,
            )

    def _enforce_rate_limit(request: Request) -> None:
        allowed, retry_after = request.app.state.rate_limiter.allow(_client_key(request))
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

    @app.get("/health", response_model=HealthResponse)
    def health(svc: BoardGameRAGService = Depends(get_service)) -> HealthResponse:
        return HealthResponse(**svc.check_health())

    @app.get("/games", response_model=list[GameInfo])
    def list_games(svc: BoardGameRAGService = Depends(get_service)) -> list[GameInfo]:
        return svc.get_games()

    @app.post("/chat", response_model=ChatResponse)
    def chat(
        payload: ChatRequest,
        request: Request,
        svc: BoardGameRAGService = Depends(get_service),
    ) -> ChatResponse:
        _enforce_rate_limit(request)
        try:
            result = svc.answer_question(payload)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to process question: {exc}",
            ) from exc
        return ChatResponse(**result)

    @app.post("/chat/stream")
    def chat_stream(
        payload: ChatRequest,
        request: Request,
        svc: BoardGameRAGService = Depends(get_service),
    ) -> StreamingResponse:
        _enforce_rate_limit(request)

        def _event_stream():
            try:
                for event_name, data in svc.iter_answer_events(payload):
                    yield f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
                yield "event: done\ndata: {}\n\n"
            except Exception as exc:
                err_payload = {"detail": str(exc)}
                yield f"event: error\ndata: {json.dumps(err_payload, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            _event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/sessions/{session_id}", response_model=SessionDetailResponse)
    def get_session(
        session_id: str,
        svc: BoardGameRAGService = Depends(get_service),
    ) -> SessionDetailResponse:
        session = svc.get_session(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
        return SessionDetailResponse(**session)

    @app.delete("/sessions/{session_id}")
    def delete_session(
        session_id: str,
        svc: BoardGameRAGService = Depends(get_service),
    ) -> dict[str, Any]:
        deleted = svc.delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
        return {"status": "deleted", "session_id": session_id}

    @app.get("/sources/{chunk_id:path}", response_model=ChunkSourceDetail)
    def get_source(
        chunk_id: str,
        svc: BoardGameRAGService = Depends(get_service),
    ) -> ChunkSourceDetail:
        record = svc.get_source(chunk_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Chunk not found: {chunk_id}")
        return ChunkSourceDetail(
            chunk_id=str(record.get("chunk_id", chunk_id)),
            doc_id=record.get("doc_id"),
            game_id=record.get("game_id"),
            game_name=record.get("game_name"),
            title=record.get("title"),
            heading_path=record.get("heading_path"),
            source_url=record.get("source_url"),
            source_name=record.get("source_name"),
            source_tier=record.get("source_tier"),
            rights_status=record.get("rights_status"),
            edition=record.get("edition_id") or record.get("edition"),
            expansion_id=record.get("expansion_id"),
            text=str(record.get("text") or ""),
            markdown_content=record.get("markdown_content"),
        )

    @app.post("/feedback", response_model=FeedbackResponse)
    def feedback(
        payload: FeedbackRequest,
        request: Request,
        svc: BoardGameRAGService = Depends(get_service),
    ) -> FeedbackResponse:
        _enforce_rate_limit(request)
        feedback_id = svc.save_feedback(payload)
        return FeedbackResponse(status="saved", feedback_id=feedback_id)

    return app


app = create_app()
