"""DD3: in-memory cache + single-flight for dashboard app-flow scans.

The dashboard scan (optionally with diagnosis) can be expensive on a live
cluster. This module lets the API serve a shared cached report instantly and
lets a background task refresh it on a schedule, without changing the report
shape. When the TTL is 0 the cache is bypassed (each request scans live), which
preserves the original behavior.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

_LOCK = threading.Lock()
_CACHE: dict[str, dict[str, Any]] = {}


def _key(namespace: str | None, app_filter: str, probe: bool | None) -> str:
    return f"{namespace or ''}|{app_filter}|{probe}"


def get_report(
    scan_fn: Callable[[], dict],
    *,
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    ttl_sec: int,
    refresh: bool = False,
) -> dict:
    """Return a cached report when fresh, else scan (single-flight) and cache.

    ``ttl_sec <= 0`` disables caching: always scans live. ``refresh=True``
    forces a fresh scan and updates the cache.
    """
    key = _key(namespace, app_filter, probe)

    if ttl_sec <= 0:
        report = scan_fn()
        # Still record last result so peek()/manual refresh have something.
        with _LOCK:
            _CACHE[key] = {"report": report, "ts": time.monotonic()}
        return report

    if not refresh:
        fresh = _fresh(key, ttl_sec)
        if fresh is not None:
            return fresh

    with _LOCK:
        # Re-check inside the lock: another caller may have just refreshed.
        if not refresh:
            entry = _CACHE.get(key)
            if entry and (time.monotonic() - entry["ts"]) < ttl_sec:
                return entry["report"]
        report = scan_fn()
        _CACHE[key] = {"report": report, "ts": time.monotonic()}
        return report


def store(
    *,
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    report: dict,
) -> None:
    """Store a report produced elsewhere (e.g. the background scheduler)."""
    with _LOCK:
        _CACHE[_key(namespace, app_filter, probe)] = {
            "report": report,
            "ts": time.monotonic(),
        }


def peek(
    namespace: str | None, app_filter: str, probe: bool | None
) -> dict | None:
    """Return the cached report dict (no freshness check), or None."""
    entry = _CACHE.get(_key(namespace, app_filter, probe))
    return entry["report"] if entry else None


def clear() -> None:
    with _LOCK:
        _CACHE.clear()


def _fresh(key: str, ttl_sec: int) -> dict | None:
    entry = _CACHE.get(key)
    if entry and (time.monotonic() - entry["ts"]) < ttl_sec:
        return entry["report"]
    return None
