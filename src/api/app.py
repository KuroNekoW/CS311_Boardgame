"""FastAPI application factory and HTTP endpoints."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from .schemas import (
    ChatRequest,
    ChatResponse,
    ChunkSourceDetail,
    FeedbackRequest,
    FeedbackResponse,
    GameInfo,
    HealthResponse,
)
from .service import BoardGameRAGService


def _allowed_origins() -> list[str]:
    raw = os.getenv("BOARDGAME_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def get_service(request: Request) -> BoardGameRAGService:
    return request.app.state.rag_service


def create_app(service: BoardGameRAGService | None = None) -> FastAPI:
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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_allowed_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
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
        svc: BoardGameRAGService = Depends(get_service),
    ) -> ChatResponse:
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
        svc: BoardGameRAGService = Depends(get_service),
    ) -> FeedbackResponse:
        feedback_id = svc.save_feedback(payload)
        return FeedbackResponse(status="saved", feedback_id=feedback_id)

    return app


app = create_app()
