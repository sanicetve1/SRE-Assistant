"""DD3 / P8 cache shim — same public API, backed by NamespaceReportCache."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from app.runtime.namespace_cache import (
    namespace_report_cache,
    report_key,
    utc_now_iso,
)


def _key(
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    variant: str = "full",
) -> str:
    return report_key(namespace, app_filter, probe, variant)


def get_report(
    scan_fn: Callable[[], dict],
    *,
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    ttl_sec: int,
    refresh: bool = False,
    variant: str = "full",
) -> dict:
    """Return report with cache metadata; refresh when stale/forced.

    ``ttl_sec <= 0`` disables caching: always scans live. ``refresh=True``
    forces a fresh scan and updates the cache.
    """
    key = _key(namespace, app_filter, probe, variant)
    now = time.monotonic()

    if ttl_sec <= 0:
        return _scan_and_store(key, scan_fn, cache_hit=False, ttl_sec=ttl_sec)

    if not refresh:
        entry = namespace_report_cache.get_entry(key)
        if entry is not None and (now - float(entry.get("ts", 0))) < ttl_sec:
            return _with_meta(entry["report"], entry, cache_hit=True, ttl_sec=ttl_sec)

    # Re-check after potential concurrent refresh.
    if not refresh:
        entry = namespace_report_cache.get_entry(key)
        if entry is not None and (time.monotonic() - float(entry.get("ts", 0))) < ttl_sec:
            return _with_meta(entry["report"], entry, cache_hit=True, ttl_sec=ttl_sec)

    try:
        return _scan_and_store(key, scan_fn, cache_hit=False, ttl_sec=ttl_sec)
    except Exception as exc:
        entry = namespace_report_cache.get_entry(key)
        if entry:
            # Preserve age (ts) while recording the failure.
            entry["scan_status"] = "error"
            entry["last_error"] = str(exc)
            entry["scan_finished_at"] = utc_now_iso()
            namespace_report_cache.provider.set(key, entry)
            return _with_meta(
                entry["report"],
                entry,
                cache_hit=True,
                ttl_sec=ttl_sec,
                stale_reason="scan_failed",
            )
        raise


def store(
    *,
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    report: dict,
    variant: str = "full",
) -> None:
    """Store a report produced elsewhere (e.g. the background scheduler)."""
    key = _key(namespace, app_filter, probe, variant)
    namespace_report_cache.put_entry(key, report, scan_duration_ms=0)


def peek(
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    variant: str = "full",
) -> dict | None:
    """Return the cached report dict (no freshness check), or None."""
    entry = namespace_report_cache.get_entry(_key(namespace, app_filter, probe, variant))
    return entry["report"] if entry else None


def peek_entry(
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    variant: str = "full",
) -> dict[str, Any] | None:
    """Return full cache entry including metadata, or None."""
    return namespace_report_cache.get_entry(_key(namespace, app_filter, probe, variant))


def clear() -> None:
    namespace_report_cache.clear()


def merge_app_report(
    *,
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    app_report: dict,
    generated_at: str,
    variant: str = "full",
) -> dict | None:
    """Merge one app result into a cached report; return merged view or None."""
    key = _key(namespace, app_filter, probe, variant)
    entry = namespace_report_cache.get_entry(key)
    if not entry or not isinstance(entry.get("report"), dict):
        return None
    report = dict(entry["report"])
    apps = list(report.get("apps") or [])
    ns = app_report.get("namespace")
    name = app_report.get("app")
    replaced = False
    for idx, item in enumerate(apps):
        if (
            isinstance(item, dict)
            and item.get("namespace") == ns
            and item.get("app") == name
        ):
            apps[idx] = app_report
            replaced = True
            break
    if not replaced:
        apps.append(app_report)
    report["apps"] = apps
    report["generated_at"] = generated_at
    summary: dict[str, int] = {}
    for item in apps:
        st = (item or {}).get("overall_status")
        if st:
            summary[st] = summary.get(st, 0) + 1
    report["summary"] = summary
    entry = namespace_report_cache.put_entry(
        key,
        report,
        scan_status="success",
        scan_started_at=entry.get("scan_started_at"),
        scan_duration_ms=int(entry.get("scan_duration_ms") or 0),
        last_error=None,
    )
    return _with_meta(report, entry, cache_hit=True, ttl_sec=0)


def _scan_and_store(
    key: str,
    scan_fn: Callable[[], dict],
    *,
    cache_hit: bool,
    ttl_sec: int,
) -> dict:
    started_mono = time.monotonic()
    started_iso = utc_now_iso()
    report = scan_fn()
    finished_mono = time.monotonic()
    entry = namespace_report_cache.put_entry(
        key,
        report,
        scan_status="success",
        scan_started_at=started_iso,
        scan_finished_at=utc_now_iso(),
        scan_duration_ms=int((finished_mono - started_mono) * 1000),
        last_error=None,
    )
    return _with_meta(report, entry, cache_hit=cache_hit, ttl_sec=ttl_sec)


def _with_meta(
    report: dict,
    entry: dict[str, Any],
    *,
    cache_hit: bool,
    ttl_sec: int,
    stale_reason: str | None = None,
    refresh_enqueued: bool = False,
) -> dict:
    out = dict(report)
    age_sec = max(0, int(time.monotonic() - float(entry.get("ts", time.monotonic()))))
    out["_cache"] = {
        "cache_hit": cache_hit,
        "cache_age_sec": age_sec,
        "ttl_sec": ttl_sec,
        "scan_status": entry.get("scan_status", "success"),
        "scan_started_at": entry.get("scan_started_at"),
        "scan_finished_at": entry.get("scan_finished_at"),
        "scan_duration_ms": entry.get("scan_duration_ms"),
        "last_error": entry.get("last_error"),
        "stale_reason": stale_reason,
        "refresh_enqueued": refresh_enqueued,
    }
    return out


# Re-export for callers that imported _utc_now_iso historically (tests may not).
_utc_now_iso = utc_now_iso
