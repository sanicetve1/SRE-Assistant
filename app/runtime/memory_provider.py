"""In-memory CacheProvider for single-instance deployments."""

from __future__ import annotations

import threading
import time
from typing import Any


class MemoryCacheProvider:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._store: dict[str, dict[str, Any]] = {}

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at = entry.get("expires_at")
            if expires_at is not None and time.monotonic() >= float(expires_at):
                del self._store[key]
                return None
            return entry.get("value")

    def set(self, key: str, value: Any, *, ttl_sec: int | None = None) -> None:
        expires_at = None
        if ttl_sec is not None and ttl_sec > 0:
            expires_at = time.monotonic() + float(ttl_sec)
        with self._lock:
            self._store[key] = {"value": value, "expires_at": expires_at}

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def exists(self, key: str) -> bool:
        return self.get(key) is not None

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def keys(self, prefix: str = "") -> list[str]:
        with self._lock:
            if not prefix:
                return list(self._store.keys())
            return [k for k in self._store if k.startswith(prefix)]
