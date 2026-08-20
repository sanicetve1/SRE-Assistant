"""Per-namespace background scan scheduler (Production Runtime Lite)."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

from app import config as app_config

logger = logging.getLogger(__name__)


class NamespaceScheduler:
    """Refresh watched namespaces on an interval without blocking the API."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._inflight: set[str] = set()
        self._inflight_lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pending: set[tuple[str | None, str, bool | None, str]] = set()
        self._pending_lock = threading.Lock()

    def status(self) -> dict[str, Any]:
        with self._inflight_lock:
            inflight = sorted(self._inflight)
        with self._pending_lock:
            pending = [
                {
                    "namespace": n,
                    "app_filter": f,
                    "probe": p,
                    "variant": v,
                }
                for (n, f, p, v) in sorted(self._pending, key=lambda x: str(x))
            ]
        return {
            "running": self._task is not None and not self._task.done(),
            "inflight": inflight,
            "pending_refresh": pending,
        }

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.create_task(self._loop_forever())
        logger.info("runtime scheduler: started")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except (asyncio.CancelledError, Exception):
            pass
        self._task = None
        logger.info("runtime scheduler: stopped")

    def enqueue_refresh(
        self,
        namespace: str | None,
        app_filter: str = "all",
        probe: bool | None = None,
        variant: str = "full",
    ) -> None:
        item = (namespace, app_filter, probe, variant if variant in {"full", "summary"} else "full")
        with self._pending_lock:
            self._pending.add(item)

    async def _loop_forever(self) -> None:
        from app.runtime.service import effective_scan_interval_sec

        # First pass soon after startup so cache warms quickly.
        await asyncio.sleep(1)
        while True:
            interval = max(5, effective_scan_interval_sec())
            try:
                await self._drain_pending()
                await self._scan_watch_namespaces()
            except Exception:
                logger.warning("runtime scheduler cycle failed", exc_info=True)
            await asyncio.sleep(interval)

    async def _drain_pending(self) -> None:
        with self._pending_lock:
            items = list(self._pending)
            self._pending.clear()
        for namespace, app_filter, probe, variant in items:
            await self._scan_one(
                namespace,
                app_filter=app_filter,
                probe=probe,
                light=(variant == "summary"),
            )

    async def _scan_watch_namespaces(self) -> None:
        namespaces = list(getattr(app_config, "WATCH_NAMESPACES", []) or [])
        # Match UI cache key when HTTP probe is enabled (p:True vs p:None).
        probe = True if getattr(app_config, "DASHBOARD_PROBE_ROUTES", False) else None
        if not namespaces:
            # Preserve legacy behavior: one scan across configured watch set / all.
            await self._scan_one(None, app_filter="all", probe=probe, light=False)
            return

        max_workers = int(getattr(app_config, "RUNTIME_MAX_NAMESPACE_WORKERS", 4) or 4)
        sem = asyncio.Semaphore(max(1, max_workers))

        async def _bounded(ns: str) -> None:
            async with sem:
                await self._scan_one(ns, app_filter="all", probe=probe, light=False)

        await asyncio.gather(*[_bounded(ns) for ns in namespaces])

    async def _scan_one(
        self,
        namespace: str | None,
        *,
        app_filter: str,
        probe: bool | None,
        light: bool,
    ) -> None:
        key = namespace or "_all"
        with self._inflight_lock:
            if key in self._inflight:
                logger.debug("runtime scheduler: skip duplicate scan for %s", key)
                return
            self._inflight.add(key)
        try:
            from app.runtime.service import runtime_service

            await asyncio.to_thread(
                runtime_service.scan_and_store,
                namespace=namespace,
                app_filter=app_filter,
                probe=probe,
                light=light,
            )
            logger.info("runtime scheduler: refreshed namespace=%s", key)
        except Exception:
            logger.warning(
                "runtime scheduler: scan failed namespace=%s", key, exc_info=True
            )
        finally:
            with self._inflight_lock:
                self._inflight.discard(key)


namespace_scheduler = NamespaceScheduler()
