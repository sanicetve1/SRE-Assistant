"""Process-local runtime metrics for Production Runtime Lite."""

from __future__ import annotations

import threading
import time
from typing import Any


class RuntimeMetrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.cache_hits = 0
        self.cache_misses = 0
        self.cache_stale_serves = 0
        self.scans_started = 0
        self.scans_succeeded = 0
        self.scans_failed = 0
        self.apps_scanned = 0
        self.openshift_calls_est = 0
        self._scan_durations_ms: list[int] = []
        self._namespace_last: dict[str, dict[str, Any]] = {}
        self._workers: dict[str, str] = {}

    def record_hit(self) -> None:
        with self._lock:
            self.cache_hits += 1

    def record_miss(self) -> None:
        with self._lock:
            self.cache_misses += 1

    def record_stale(self) -> None:
        with self._lock:
            self.cache_stale_serves += 1

    def record_scan_start(self, namespace: str | None) -> None:
        key = namespace or "_all"
        with self._lock:
            self.scans_started += 1
            self._workers[key] = "scanning"

    def record_scan_success(
        self,
        namespace: str | None,
        *,
        duration_ms: int,
        apps: int,
        api_calls_est: int = 0,
    ) -> None:
        key = namespace or "_all"
        with self._lock:
            self.scans_succeeded += 1
            self.apps_scanned += max(0, apps)
            self.openshift_calls_est += max(0, api_calls_est)
            self._scan_durations_ms.append(duration_ms)
            if len(self._scan_durations_ms) > 200:
                self._scan_durations_ms = self._scan_durations_ms[-200:]
            self._namespace_last[key] = {
                "last_scan_at": time.time(),
                "last_duration_ms": duration_ms,
                "apps": apps,
                "status": "ok",
            }
            self._workers[key] = "idle"

    def record_scan_failure(self, namespace: str | None, error: str) -> None:
        key = namespace or "_all"
        with self._lock:
            self.scans_failed += 1
            self._namespace_last[key] = {
                "last_scan_at": time.time(),
                "last_error": error[:300],
                "status": "error",
            }
            self._workers[key] = "idle"

    def set_worker(self, namespace: str | None, status: str) -> None:
        with self._lock:
            self._workers[namespace or "_all"] = status

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            durations = list(self._scan_durations_ms)
            avg = int(sum(durations) / len(durations)) if durations else 0
            return {
                "cache_hits": self.cache_hits,
                "cache_misses": self.cache_misses,
                "cache_stale_serves": self.cache_stale_serves,
                "scans_started": self.scans_started,
                "scans_succeeded": self.scans_succeeded,
                "scans_failed": self.scans_failed,
                "apps_scanned": self.apps_scanned,
                "openshift_calls_est": self.openshift_calls_est,
                "average_scan_time_ms": avg,
                "namespaces": dict(self._namespace_last),
                "workers": dict(self._workers),
            }

    def reset(self) -> None:
        with self._lock:
            self.__init__()


runtime_metrics = RuntimeMetrics()
