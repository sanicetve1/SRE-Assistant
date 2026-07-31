"""E4 — namespace-level root-cause evaluator for quota/capacity storms."""

from __future__ import annotations

from typing import Any


def evaluate_namespace_root_causes(
    *,
    namespace_platform: list[dict[str, Any]] | None,
    apps: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Return banner payloads when namespace pressure correlates with failing apps."""
    banners: list[dict[str, Any]] = []
    apps = apps or []
    for ns_row in namespace_platform or []:
        if not isinstance(ns_row, dict):
            continue
        ns = str(ns_row.get("namespace") or "")
        if not ns:
            continue
        failing = [
            a
            for a in apps
            if isinstance(a, dict)
            and a.get("namespace") == ns
            and a.get("overall_status") in {"fail", "warn", "degraded"}
        ]
        quota_hits = _quota_exhausted(ns_row.get("resource_quotas"))
        capacity = ns_row.get("capacity") or {}
        headroom_hot = _headroom_exhausted(capacity)
        unsched = int(capacity.get("unschedulable_pods") or 0) if isinstance(capacity, dict) else 0

        if not quota_hits and not headroom_hot and unsched <= 0:
            continue
        if len(failing) < 1 and not quota_hits:
            continue

        reasons: list[str] = []
        if quota_hits:
            reasons.append("quota exhausted: " + ", ".join(quota_hits[:3]))
        if headroom_hot:
            reasons.append(headroom_hot)
        if unsched > 0:
            reasons.append(f"{unsched} unschedulable pod(s)")

        banners.append(
            {
                "namespace": ns,
                "severity": "high" if quota_hits or unsched else "medium",
                "title": f"Namespace pressure in {ns}",
                "detail": "; ".join(reasons),
                "affected_apps": len(failing),
                "affected_app_names": [str(a.get("app")) for a in failing[:8]],
            }
        )
    return banners


def _quota_exhausted(group: Any) -> list[str]:
    if not isinstance(group, dict):
        return []
    hits: list[str] = []
    for item in group.get("items") or []:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or "quota"
        for m in item.get("metrics") or []:
            if not isinstance(m, dict):
                continue
            pct = m.get("pct")
            try:
                if pct is not None and float(pct) >= 95.0:
                    hits.append(f"{name}/{m.get('label') or m.get('key')} {pct:.0f}%")
            except (TypeError, ValueError):
                continue
    return hits


def _headroom_exhausted(capacity: Any) -> str | None:
    if not isinstance(capacity, dict):
        return None
    parts: list[str] = []
    for key, label in (("cpu_headroom_pct", "CPU"), ("mem_headroom_pct", "memory")):
        val = capacity.get(key)
        try:
            if val is not None and float(val) <= 5.0:
                parts.append(f"{label} headroom {val:.0f}%")
        except (TypeError, ValueError):
            continue
    return ", ".join(parts) if parts else None
