"""Namespace-isolated report cache backed by a CacheProvider."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime
from typing import Any

from app.runtime.cache_provider import CacheProvider
from app.runtime.memory_provider import MemoryCacheProvider


def report_key(
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    variant: str = "full",
) -> str:
    ns = namespace or "_all"
    v = variant if variant in {"full", "summary"} else "full"
    return f"ns:{ns}:v:{v}:f:{app_filter}:p:{probe}"


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class NamespaceReportCache:
    """Stores full/summary AppFlows reports per namespace (+ filter/probe)."""

    def __init__(self, provider: CacheProvider | None = None) -> None:
        self._provider = provider or MemoryCacheProvider()
        self._meta_lock = threading.Lock()
        # Soft TTL tracking independent of provider TTL (provider may be permanent).
        self._ages: dict[str, float] = {}

    @property
    def provider(self) -> CacheProvider:
        return self._provider

    def get_entry(self, key: str) -> dict[str, Any] | None:
        value = self._provider.get(key)
        if not isinstance(value, dict) or "report" not in value:
            return None
        return value

    def put_entry(
        self,
        key: str,
        report: dict,
        *,
        scan_status: str = "success",
        scan_started_at: str | None = None,
        scan_finished_at: str | None = None,
        scan_duration_ms: int = 0,
        last_error: str | None = None,
    ) -> dict[str, Any]:
        now = time.monotonic()
        entry = {
            "report": report,
            "ts": now,
            "scan_status": scan_status,
            "scan_started_at": scan_started_at or utc_now_iso(),
            "scan_finished_at": scan_finished_at or utc_now_iso(),
            "scan_duration_ms": scan_duration_ms,
            "last_error": last_error,
            "namespace": _ns_from_key(key),
            "last_updated": utc_now_iso(),
        }
        self._provider.set(key, entry)
        with self._meta_lock:
            self._ages[key] = now
        return entry

    def delete(self, key: str) -> None:
        self._provider.delete(key)
        with self._meta_lock:
            self._ages.pop(key, None)

    def clear(self) -> None:
        self._provider.clear()
        with self._meta_lock:
            self._ages.clear()

    def is_fresh(self, key: str, ttl_sec: int, *, now: float | None = None) -> bool:
        if ttl_sec <= 0:
            return False
        entry = self.get_entry(key)
        if entry is None:
            return False
        mono = now if now is not None else time.monotonic()
        return (mono - float(entry.get("ts", 0))) < ttl_sec

    def age_sec(self, entry: dict[str, Any]) -> int:
        return max(0, int(time.monotonic() - float(entry.get("ts", time.monotonic()))))

    def namespace_status(self) -> dict[str, Any]:
        """Summary of cached namespaces for /api/runtime."""
        out: dict[str, Any] = {}
        for key in self._provider.keys("ns:"):
            entry = self.get_entry(key)
            if not entry:
                continue
            ns = entry.get("namespace") or _ns_from_key(key)
            report = entry.get("report") or {}
            apps = report.get("apps") or []
            info = out.setdefault(
                ns,
                {
                    "keys": [],
                    "apps": 0,
                    "last_updated": entry.get("last_updated"),
                    "scan_status": entry.get("scan_status"),
                    "cache_age_sec": self.age_sec(entry),
                },
            )
            info["keys"].append(key)
            info["apps"] = max(info["apps"], len(apps) if isinstance(apps, list) else 0)
            if entry.get("last_updated"):
                info["last_updated"] = entry.get("last_updated")
            info["cache_age_sec"] = self.age_sec(entry)
        return out


def _ns_from_key(key: str) -> str:
    # ns:{name}:v:...
    parts = key.split(":")
    if len(parts) >= 2 and parts[0] == "ns":
        return parts[1]
    return "_all"


# Process singleton used by shim + runtime service.
namespace_report_cache = NamespaceReportCache()
