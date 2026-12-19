"""FastAPI backend for the Board Game Rules RAG chatbot."""

from .app import app, create_app

__all__ = ["app", "create_app"]
