"""SQLite-backed multi-turn session store with edition-safe sliding window."""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from boardgame_rag.config import SESSION_HISTORY_WINDOW, SESSIONS_DB_PATH


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SessionStore:
    """Persists chat sessions and messages in SQLite.

    History retrieval filters strictly by ``game_id`` and ``edition_id`` so
    follow-up turns never mix rules across different games or editions.
    """

    def __init__(
        self,
        db_path: Path = SESSIONS_DB_PATH,
        *,
        default_window: int = SESSION_HISTORY_WINDOW,
    ) -> None:
        self.db_path = Path(db_path)
        self.default_window = default_window
        self._lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    game_id TEXT,
                    edition_id TEXT,
                    expansion_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    game_id TEXT,
                    edition_id TEXT,
                    expansion_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                        ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id)"
            )
            conn.commit()

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def ensure_session(
        self,
        session_id: str | None = None,
        *,
        game_id: str | None = None,
        edition_id: str | None = None,
        expansion_id: str | None = None,
    ) -> dict[str, Any]:
        sid = session_id.strip() if session_id and session_id.strip() else str(uuid.uuid4())
        now = _utc_now()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (sid,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO sessions (session_id, game_id, edition_id, expansion_id, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (sid, game_id, edition_id, expansion_id, now, now),
                )
                conn.commit()
                return {
                    "session_id": sid,
                    "game_id": game_id,
                    "edition_id": edition_id,
                    "expansion_id": expansion_id,
                    "created_at": now,
                    "updated_at": now,
                }
            return dict(row)

    def update_scope(
        self,
        session_id: str,
        *,
        game_id: str | None,
        edition_id: str | None,
        expansion_id: str | None,
    ) -> None:
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET game_id = ?, edition_id = ?, expansion_id = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (game_id, edition_id, expansion_id, now, session_id),
            )
            conn.commit()

    def append_turn(
        self,
        session_id: str,
        *,
        user_message: str,
        assistant_message: str,
        game_id: str | None = None,
        edition_id: str | None = None,
        expansion_id: str | None = None,
    ) -> None:
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (session_id, role, content, game_id, edition_id, expansion_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, "user", user_message, game_id, edition_id, expansion_id, now),
            )
            conn.execute(
                """
                INSERT INTO messages (session_id, role, content, game_id, edition_id, expansion_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, "assistant", assistant_message, game_id, edition_id, expansion_id, now),
            )
            conn.execute(
                """
                UPDATE sessions
                SET game_id = ?, edition_id = ?, expansion_id = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (game_id, edition_id, expansion_id, now, session_id),
            )
            conn.commit()

    def get_history(
        self,
        session_id: str,
        *,
        game_id: str | None = None,
        edition_id: str | None = None,
        window: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return the last ``window`` messages matching the exact game/edition scope.

        When ``game_id`` or ``edition_id`` changes from an earlier turn, older
        messages from the previous scope are excluded so rules never mix.
        """
        limit = self.default_window if window is None else max(0, window)
        if limit == 0:
            return []
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content, game_id, edition_id, expansion_id, created_at
                FROM messages
                WHERE session_id = ?
                  AND COALESCE(game_id, '') = COALESCE(?, '')
                  AND COALESCE(edition_id, '') = COALESCE(?, '')
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, game_id, edition_id, limit),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def delete_session(self, session_id: str) -> bool:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            cur = conn.execute(
                "DELETE FROM sessions WHERE session_id = ?",
                (session_id,),
            )
            conn.commit()
            return cur.rowcount > 0
