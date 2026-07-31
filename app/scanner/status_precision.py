"""E3 — fold metrics/restarts into overall app status (degraded)."""

from __future__ import annotations

from typing import Any


def apply_degraded_status(
    overall: str,
    *,
    enrichment: Any = None,
    matched_pods: list[dict] | None = None,
) -> str:
    """Elevate ``pass`` → ``degraded`` when CPU/Mem or restart pressure is high.

    Never downgrades fail/warn/no_access/unavailable. CrashLoop / 0-ready already
    surface as fail via hops — this only catches green-but-stressed apps.
    """
    if overall != "pass":
        return overall

    cpu = None
    mem = None
    if enrichment is not None:
        am = getattr(enrichment, "app_metrics", None)
        if am is None and isinstance(enrichment, dict):
            am = enrichment.get("app_metrics")
        if am is not None:
            cpu = getattr(am, "cpu_pct", None) if not isinstance(am, dict) else am.get("cpu_pct")
            mem = getattr(am, "mem_pct", None) if not isinstance(am, dict) else am.get("mem_pct")
        if _pct_hot(cpu) or _pct_hot(mem):
            return "degraded"

    restarts = _restart_count(enrichment, matched_pods)
    if restarts > 3:
        return "degraded"
    return overall


def _pct_hot(value: Any) -> bool:
    try:
        return value is not None and float(value) > 90.0
    except (TypeError, ValueError):
        return False


def _restart_count(enrichment: Any, matched_pods: list[dict] | None) -> int:
    total = 0
    if enrichment is not None:
        pods = getattr(enrichment, "pods", None)
        if pods is None and isinstance(enrichment, dict):
            pods = enrichment.get("pods")
        for pod in pods or []:
            containers = getattr(pod, "containers", None)
            if containers is None and isinstance(pod, dict):
                containers = pod.get("containers")
            for c in containers or []:
                r = getattr(c, "restarts", None) if not isinstance(c, dict) else c.get("restarts")
                try:
                    total += int(r or 0)
                except (TypeError, ValueError):
                    pass
        if total:
            return total

    for pod in matched_pods or []:
        for cs in (pod.get("status") or {}).get("containerStatuses") or []:
            try:
                total += int(cs.get("restartCount") or cs.get("restart_count") or 0)
            except (TypeError, ValueError):
                pass
    return total
