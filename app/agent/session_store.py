"""SessionStore protocol and SQLite implementation.

Graph nodes depend on this interface only — never on SQLite directly.
"""

import json
from typing import Protocol

from app.agent.checkpointer import get_connection
from app.agent.state import AgentState, merge_loaded_state


class SessionStore(Protocol):
    async def load(self, thread_id: str) -> AgentState | None: ...

    async def save(self, thread_id: str, state: AgentState) -> None: ...


class SqliteSessionStore:
    """Phase 1 store: one row per thread_id, full state as JSON."""

    def __init__(self, db_path: str | None = None) -> None:
        self._db_path = db_path

    async def load(self, thread_id: str) -> AgentState | None:
        conn = get_connection(self._db_path)
        try:
            row = conn.execute(
                "SELECT state_json FROM sessions WHERE thread_id = ?",
                (thread_id,),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        return merge_loaded_state(json.loads(row[0]))

    async def save(self, thread_id: str, state: AgentState) -> None:
        conn = get_connection(self._db_path)
        try:
            conn.execute(
                """
                INSERT INTO sessions (thread_id, state_json, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(thread_id)
                DO UPDATE SET state_json = excluded.state_json,
                              updated_at = CURRENT_TIMESTAMP
                """,
                (thread_id, json.dumps(state)),
            )
            conn.commit()
        finally:
            conn.close()
