"""Cache-first serving helpers for Production Runtime Lite."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from app import config as app_config
from app.runtime.metrics import runtime_metrics
from app.scanner import app_flows_cache

logger = logging.getLogger(__name__)


def effective_scan_interval_sec() -> int:
    """TTL / scheduler interval used when cache-first is enabled."""
    configured = int(getattr(app_config, "DASHBOARD_SCAN_INTERVAL_SEC", 0) or 0)
    if configured > 0:
        return configured
    return int(getattr(app_config, "RUNTIME_SCAN_INTERVAL_SEC", 30) or 30)


def cache_first_enabled() -> bool:
    return bool(getattr(app_config, "ENABLE_CACHE_FIRST_RUNTIME", False))


def filter_report_to_namespace(report: dict, namespace: str | None) -> dict:
    """Drop apps/platform rows that do not belong to ``namespace``.

    Defense in depth for cache/UI races: when a namespace is requested, never
    return apps from other namespaces even if a stale multi-ns report was stored.
    """
    if not namespace or not isinstance(report, dict):
        return report
    out = dict(report)
    apps = [
        a
        for a in (report.get("apps") or [])
        if isinstance(a, dict) and a.get("namespace") == namespace
    ]
    out["apps"] = apps
    summary: dict[str, int] = {}
    for app in apps:
        status = str(app.get("overall_status") or "")
        if status:
            summary[status] = summary.get(status, 0) + 1
    out["summary"] = summary
    platform = report.get("namespace_platform")
    if isinstance(platform, list):
        out["namespace_platform"] = [
            row
            for row in platform
            if isinstance(row, dict) and row.get("namespace") == namespace
        ]
    banners = report.get("namespace_banners")
    if isinstance(banners, list):
        out["namespace_banners"] = [
            row
            for row in banners
            if isinstance(row, dict) and row.get("namespace") == namespace
        ]
    return out


def get_flows_report(
    scan_fn: Callable[[], dict],
    *,
    namespace: str | None,
    app_filter: str,
    probe: bool | None,
    refresh: bool = False,
    variant: str = "full",
    enqueue_refresh: Callable[[str | None, str, bool | None, str], None] | None = None,
) -> dict:
    """Serve flows from cache when Runtime Lite is on; else legacy get_report."""
    ttl = (
        effective_scan_interval_sec()
        if cache_first_enabled()
        else int(getattr(app_config, "DASHBOARD_SCAN_INTERVAL_SEC", 0) or 0)
    )

    if not cache_first_enabled():
        return filter_report_to_namespace(
            app_flows_cache.get_report(
                scan_fn,
                namespace=namespace,
                app_filter=app_filter,
                probe=probe,
                ttl_sec=ttl,
                refresh=refresh,
                variant=variant,
            ),
            namespace,
        )

    if refresh:
        runtime_metrics.record_miss()
        report = app_flows_cache.get_report(
            scan_fn,
            namespace=namespace,
            app_filter=app_filter,
            probe=probe,
            ttl_sec=ttl,
            refresh=True,
            variant=variant,
        )
        return filter_report_to_namespace(report, namespace)

    entry = app_flows_cache.peek_entry(namespace, app_filter, probe, variant)
    if entry is None and variant == "summary":
        # Prefer projecting from a warm full report when present.
        full_entry = app_flows_cache.peek_entry(namespace, app_filter, probe, "full")
        if full_entry is not None:
            entry = full_entry
            variant_served = "full"
        else:
            variant_served = variant
    else:
        variant_served = variant

    if entry is not None:
        age = time.monotonic() - float(entry.get("ts", 0))
        fresh = age < ttl
        report = dict(entry["report"])
        meta_report = app_flows_cache._with_meta(  # noqa: SLF001 — shared meta helper
            report,
            entry,
            cache_hit=True,
            ttl_sec=ttl,
            stale_reason=None if fresh else "ttl_expired",
            refresh_enqueued=False,
        )
        if fresh:
            runtime_metrics.record_hit()
            return filter_report_to_namespace(meta_report, namespace)

        runtime_metrics.record_stale()
        if enqueue_refresh is not None:
            try:
                enqueue_refresh(namespace, app_filter, probe, variant_served)
                meta_report["_cache"]["refresh_enqueued"] = True
            except Exception:
                logger.warning("failed to enqueue background refresh", exc_info=True)
        return filter_report_to_namespace(meta_report, namespace)
    # Cold miss: one synchronous warm so the UI is not empty.
    runtime_metrics.record_miss()
    return filter_report_to_namespace(
        app_flows_cache.get_report(
            scan_fn,
            namespace=namespace,
            app_filter=app_filter,
            probe=probe,
            ttl_sec=ttl,
            refresh=True,
            variant=variant,
        ),
        namespace,
    )


def run_namespace_scan(
    *,
    namespace: str | None,
    app_filter: str = "all",
    probe: bool | None = None,
    light: bool = False,
    app_name_filter: str | None = None,
) -> dict:
    """Run AppFlowScanner and record runtime metrics."""
    from app.scanner.app_flows import AppFlowScanner

    runtime_metrics.record_scan_start(namespace)
    started = time.monotonic()
    try:
        report = (
            AppFlowScanner()
            .run(
                namespace_filter=namespace,
                app_filter=app_filter,
                probe_routes=probe,
                app_name_filter=app_name_filter,
                light=light,
            )
            .model_dump()
        )
        if getattr(app_config, "DASHBOARD_LLM_FALLBACK", False) and app_name_filter is None:
            from app.diagnostic.llm_fallback import apply_llm_fallback

            report = apply_llm_fallback(report)
        duration_ms = int((time.monotonic() - started) * 1000)
        apps = report.get("apps") or []
        runtime_metrics.record_scan_success(
            namespace,
            duration_ms=duration_ms,
            apps=len(apps) if isinstance(apps, list) else 0,
            api_calls_est=_estimate_api_calls(namespace, apps if isinstance(apps, list) else []),
        )
        return report
    except Exception as exc:
        runtime_metrics.record_scan_failure(namespace, str(exc))
        raise


def _estimate_api_calls(namespace: str | None, apps: list) -> int:
    # Rough signal for /api/runtime — not exact OpenShift accounting.
    base = 7  # list routes/services/endpoints/pods/deploy/sts/events
    failing = sum(
        1
        for a in apps
        if isinstance(a, dict) and a.get("overall_status") in {"fail", "warn", "degraded"}
    )
    return base + failing * 2


class RuntimeService:
    """Facade used by FastAPI routes."""

    def get_report(self, *args: Any, **kwargs: Any) -> dict:
        return get_flows_report(*args, **kwargs)

    def scan_and_store(
        self,
        *,
        namespace: str | None,
        app_filter: str = "all",
        probe: bool | None = None,
        light: bool = False,
    ) -> dict:
        report = run_namespace_scan(
            namespace=namespace,
            app_filter=app_filter,
            probe=probe,
            light=light,
        )
        variant = "summary" if light else "full"
        app_flows_cache.store(
            namespace=namespace,
            app_filter=app_filter,
            probe=probe,
            report=report,
            variant=variant,
        )
        # Always keep a full key warm when doing a non-light scan.
        if not light:
            app_flows_cache.store(
                namespace=namespace,
                app_filter=app_filter,
                probe=probe,
                report=report,
                variant="full",
            )
        return report

    def status(self) -> dict[str, Any]:
        from app.runtime.namespace_cache import namespace_report_cache
        from app.runtime.scheduler import namespace_scheduler

        snap = runtime_metrics.snapshot()
        return {
            "cache_first_enabled": cache_first_enabled(),
            "smart_enrichment": bool(
                getattr(app_config, "ENABLE_SMART_ENRICHMENT", False)
            ),
            "scan_interval_sec": effective_scan_interval_sec()
            if cache_first_enabled()
            else int(getattr(app_config, "DASHBOARD_SCAN_INTERVAL_SEC", 0) or 0),
            "watch_namespaces": list(getattr(app_config, "WATCH_NAMESPACES", []) or []),
            "cache_hits": snap["cache_hits"],
            "cache_misses": snap["cache_misses"],
            "cache_stale_serves": snap["cache_stale_serves"],
            "last_scan": snap["namespaces"],
            "average_scan_time_ms": snap["average_scan_time_ms"],
            "namespaces": namespace_report_cache.namespace_status(),
            "apps_scanned": snap["apps_scanned"],
            "openshift_calls_est": snap["openshift_calls_est"],
            "workers": snap["workers"],
            "scheduler": namespace_scheduler.status(),
        }


runtime_service = RuntimeService()
