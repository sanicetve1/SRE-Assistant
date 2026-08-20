"""SQLite persistence for RCA observations, incidents, and reports."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app import config as app_config

_lock = threading.Lock()
_local = threading.local()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
  namespace TEXT NOT NULL,
  pod_uid TEXT NOT NULL,
  container_name TEXT NOT NULL,
  pod_name TEXT,
  app TEXT,
  workload_kind TEXT,
  workload_name TEXT,
  restart_count INTEGER DEFAULT 0,
  term_reason TEXT,
  term_exit INTEGER,
  term_finished_at TEXT,
  phase TEXT,
  owner_revision TEXT,
  observed_at TEXT NOT NULL,
  PRIMARY KEY (namespace, pod_uid, container_name)
);

CREATE TABLE IF NOT EXISTS incidents (
  event_key TEXT PRIMARY KEY,
  namespace TEXT NOT NULL,
  app TEXT NOT NULL,
  classification TEXT NOT NULL,
  kube_reason TEXT NOT NULL,
  rca_worthy INTEGER NOT NULL DEFAULT 1,
  old_pod TEXT,
  old_pod_uid TEXT,
  new_pod TEXT,
  new_pod_uid TEXT,
  container_name TEXT,
  restart_count INTEGER,
  occurred_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS incidents_app ON incidents (namespace, app, occurred_at DESC);

CREATE TABLE IF NOT EXISTS reports (
  report_id TEXT PRIMARY KEY,
  incident_id TEXT,
  catalog_hash TEXT,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def db_path() -> Path:
    return Path(getattr(app_config, "RCA_DB_PATH", "./data/rca.db"))


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    cached = getattr(_local, "conn", None)
    cached_path = getattr(_local, "path", None)
    if cached is not None and cached_path == str(path):
        return cached
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    _local.conn = conn
    _local.path = str(path)
    return conn


def list_observations(namespace: str) -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM observations WHERE namespace = ?", (namespace,)
    ).fetchall()
    return [dict(r) for r in rows]


def upsert_observations(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    conn = connect()
    with _lock:
        conn.executemany(
            """
            INSERT INTO observations (
              namespace, pod_uid, container_name, pod_name, app, workload_kind,
              workload_name, restart_count, term_reason, term_exit, term_finished_at,
              phase, owner_revision, observed_at
            ) VALUES (
              :namespace, :pod_uid, :container_name, :pod_name, :app, :workload_kind,
              :workload_name, :restart_count, :term_reason, :term_exit, :term_finished_at,
              :phase, :owner_revision, :observed_at
            )
            ON CONFLICT(namespace, pod_uid, container_name) DO UPDATE SET
              pod_name=excluded.pod_name,
              app=excluded.app,
              workload_kind=excluded.workload_kind,
              workload_name=excluded.workload_name,
              restart_count=excluded.restart_count,
              term_reason=excluded.term_reason,
              term_exit=excluded.term_exit,
              term_finished_at=excluded.term_finished_at,
              phase=excluded.phase,
              owner_revision=excluded.owner_revision,
              observed_at=excluded.observed_at
            """,
            rows,
        )
        conn.commit()


def _max_incidents_per_app() -> int:
    return max(1, int(getattr(app_config, "RCA_INCIDENTS_MAX_PER_APP", 3) or 3))


def insert_incident(row: dict[str, Any]) -> bool:
    """Insert if event_key is new. Returns True when a row was added."""
    conn = connect()
    now = _utc_now()
    payload = {**row, "created_at": now}
    with _lock:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO incidents (
              event_key, namespace, app, classification, kube_reason, rca_worthy,
              old_pod, old_pod_uid, new_pod, new_pod_uid, container_name,
              restart_count, occurred_at, created_at
            ) VALUES (
              :event_key, :namespace, :app, :classification, :kube_reason, :rca_worthy,
              :old_pod, :old_pod_uid, :new_pod, :new_pod_uid, :container_name,
              :restart_count, :occurred_at, :created_at
            )
            """,
            payload,
        )
        conn.commit()
        inserted = cur.rowcount > 0
    if inserted and int(row.get("rca_worthy") or 0):
        trim_incidents_for_app(str(row["namespace"]), str(row.get("app") or "unknown"))
    return inserted


def trim_incidents_for_app(namespace: str, app: str) -> int:
    """Keep only the newest RCA-worthy incidents per app; drop older rows."""
    max_keep = _max_incidents_per_app()
    conn = connect()
    rows = conn.execute(
        """
        SELECT event_key FROM incidents
        WHERE namespace = ? AND app = ? AND rca_worthy = 1
        ORDER BY occurred_at DESC, restart_count DESC, created_at DESC
        """,
        (namespace, app),
    ).fetchall()
    drop_keys = [str(r["event_key"]) for r in rows[max_keep:]]
    if not drop_keys:
        return 0
    placeholders = ",".join("?" * len(drop_keys))
    with _lock:
        conn.execute(
            f"DELETE FROM reports WHERE incident_id IN ({placeholders})",
            drop_keys,
        )
        conn.execute(
            f"DELETE FROM incidents WHERE event_key IN ({placeholders})",
            drop_keys,
        )
        conn.commit()
    return len(drop_keys)


def get_incident(event_key: str) -> dict[str, Any] | None:
    conn = connect()
    row = conn.execute(
        "SELECT * FROM incidents WHERE event_key = ?", (event_key,)
    ).fetchone()
    return dict(row) if row else None


def list_incidents(
    *,
    namespace: str,
    app: str | None = None,
    limit: int | None = None,
    rca_worthy_only: bool = True,
) -> list[dict[str, Any]]:
    conn = connect()
    cap = limit if limit is not None else _max_incidents_per_app()
    worthy_clause = " AND rca_worthy = 1" if rca_worthy_only else ""
    if app:
        rows = conn.execute(
            f"""
            SELECT * FROM incidents
            WHERE namespace = ? AND app = ?{worthy_clause}
            ORDER BY occurred_at DESC, restart_count DESC, created_at DESC
            LIMIT ?
            """,
            (namespace, app, cap),
        ).fetchall()
    else:
        rows = conn.execute(
            f"""
            SELECT * FROM (
              SELECT *, ROW_NUMBER() OVER (
                PARTITION BY app
                ORDER BY occurred_at DESC, restart_count DESC, created_at DESC
              ) AS rn
              FROM incidents
              WHERE namespace = ?{worthy_clause}
            )
            WHERE rn <= ?
            ORDER BY occurred_at DESC, restart_count DESC, created_at DESC
            """,
            (namespace, cap),
        ).fetchall()
    return [dict({k: v for k, v in dict(r).items() if k != "rn"}) for r in rows]


def incident_summary(namespace: str, app: str) -> dict[str, Any]:
    rows = list_incidents(namespace=namespace, app=app)
    if not rows:
        return {
            "rca_pending_count": 0,
            "rca_latest_reason": None,
            "rca_latest_at": None,
            "rca_latest_old_pod": None,
            "rca_latest_new_pod": None,
        }
    latest = rows[0]
    return {
        "rca_pending_count": len(rows),
        "rca_latest_reason": latest.get("kube_reason"),
        "rca_latest_at": latest.get("occurred_at"),
        "rca_latest_old_pod": latest.get("old_pod"),
        "rca_latest_new_pod": latest.get("new_pod"),
    }


def save_report(report_id: str, incident_id: str | None, catalog_hash: str, payload: dict[str, Any]) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            """
            INSERT OR REPLACE INTO reports (report_id, incident_id, catalog_hash, payload, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (report_id, incident_id, catalog_hash, json.dumps(payload), _utc_now()),
        )
        conn.commit()
