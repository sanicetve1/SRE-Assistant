"""SQLite persistence factory for the session store.

Phase 1 uses a plain SQLite key-value table managed through the SessionStore
interface. Swapping to Postgres/Redis later means adding a new SessionStore
implementation — graph nodes are unaffected.
"""

import sqlite3

from app.config import SESSION_DB_PATH, ensure_db_dir

_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS sessions (
    thread_id TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
)
"""


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Open (and initialize) the checkpoint database."""
    path = db_path or SESSION_DB_PATH
    if path != ":memory:":
        ensure_db_dir()
    conn = sqlite3.connect(path)
    conn.execute(_TABLE_DDL)
    conn.commit()
    return conn
