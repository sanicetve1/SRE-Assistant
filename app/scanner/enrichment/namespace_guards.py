"""AE5 — namespace guards (ResourceQuota/LimitRange), node conditions, events.

Pure builders. Quota/LimitRange apply to the whole namespace (not filtered by
app references). Node conditions cover only the nodes hosting the app's pods.
Events are the app's recent events, newest first.
"""

from __future__ import annotations

from typing import Any

from app.schemas.app_resources import (
    AccessState,
    EventEntry,
    LimitRangeDefaults,
    NodeCondition,
    QuotaMetric,
    ResourceGroup,
    ResourceRef,
)
from app.scanner.enrichment.usage import compute_pct, parse_cpu_millicores, parse_mem_bytes

_PRESSURE = {"MemoryPressure", "DiskPressure", "PIDPressure", "NetworkUnavailable"}

# Preferred display order for quota hard keys; remaining keys follow alphabetically.
_QUOTA_KEY_ORDER = (
    "requests.cpu",
    "requests.memory",
    "limits.cpu",
    "limits.memory",
    "pods",
    "requests.storage",
    "persistentvolumeclaims",
    "requests.ephemeral-storage",
    "limits.ephemeral-storage",
)

_QUOTA_LABELS: dict[str, str] = {
    "requests.cpu": "CPU requests",
    "requests.memory": "Memory requests",
    "limits.cpu": "CPU limits",
    "limits.memory": "Memory limits",
    "pods": "Pods",
    "requests.storage": "Storage requests",
    "persistentvolumeclaims": "PVCs",
    "requests.ephemeral-storage": "Ephemeral storage requests",
    "limits.ephemeral-storage": "Ephemeral storage limits",
    "count/pods": "Pods",
    "count/services": "Services",
    "count/secrets": "Secrets",
    "count/configmaps": "ConfigMaps",
}

_QUOTA_DETAIL_SHORT: dict[str, str] = {
    "requests.cpu": "CPU req",
    "requests.memory": "Mem req",
    "limits.cpu": "CPU lim",
    "limits.memory": "Mem lim",
    "pods": "Pods",
    "requests.storage": "Storage",
    "persistentvolumeclaims": "PVCs",
}


def _get(d: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(d, dict):
        return default
    for key in keys:
        val = d.get(key)
        if val is not None:
            return val
    return default


def _name(obj: dict) -> str:
    return (obj.get("metadata", {}) or {}).get("name", "") or ""


def _quota_label(key: str) -> str:
    if key in _QUOTA_LABELS:
        return _QUOTA_LABELS[key]
    # count/deployments.apps → Deployments
    if key.startswith("count/"):
        rest = key[6:]
        kind = rest.split(".", 1)[0]
        return kind.replace("-", " ").title()
    return key.replace(".", " ").replace("_", " ").title()


def _quota_short(key: str) -> str:
    return _QUOTA_DETAIL_SHORT.get(key, _quota_label(key))


def _quota_pct(key: str, used: str | None, hard: str) -> float | None:
    if used is None:
        return None
    kl = key.lower()
    if "cpu" in kl:
        return compute_pct(parse_cpu_millicores(used), parse_cpu_millicores(hard))
    if any(t in kl for t in ("memory", "storage", "ephemeral")):
        return compute_pct(parse_mem_bytes(used), parse_mem_bytes(hard))
    try:
        u = float(str(used).strip())
        h = float(str(hard).strip())
    except ValueError:
        return None
    return compute_pct(u, h)


def _ordered_hard_keys(hard: dict) -> list[str]:
    keys = [k for k in _QUOTA_KEY_ORDER if k in hard]
    extras = sorted(k for k in hard if k not in _QUOTA_KEY_ORDER)
    return keys + extras


def _quota_metrics(quota: dict) -> list[QuotaMetric]:
    status = quota.get("status", {}) or {}
    hard = status.get("hard") or (quota.get("spec", {}) or {}).get("hard") or {}
    used = status.get("used") or {}
    if not isinstance(hard, dict) or not hard:
        return []
    out: list[QuotaMetric] = []
    for key in _ordered_hard_keys(hard):
        h = hard.get(key)
        if h is None:
            continue
        h_str = str(h)
        u_raw = used.get(key) if isinstance(used, dict) else None
        u_str = str(u_raw) if u_raw is not None else None
        out.append(
            QuotaMetric(
                key=key,
                label=_quota_label(key),
                used=u_str,
                hard=h_str,
                pct=_quota_pct(key, u_str, h_str),
            )
        )
    return out


def _quota_detail(quota: dict) -> str | None:
    """Humanized chip detail for app cards (keeps used/hard, drops raw API keys)."""
    metrics = _quota_metrics(quota)
    if not metrics:
        return None
    parts: list[str] = []
    for m in metrics[:4]:
        short = _quota_short(m.key)
        if m.used is not None:
            parts.append(f"{short} {m.used}/{m.hard}")
        else:
            parts.append(f"{short} {m.hard}")
    return " · ".join(parts) if parts else None


def _cpu_mem_pair(res: dict | None) -> tuple[str | None, str | None]:
    if not isinstance(res, dict):
        return None, None
    cpu = res.get("cpu")
    mem = res.get("memory")
    return (str(cpu) if cpu is not None else None, str(mem) if mem is not None else None)


def _limitrange_defaults(lr: dict) -> list[LimitRangeDefaults]:
    limits = (lr.get("spec", {}) or {}).get("limits", []) or []
    out: list[LimitRangeDefaults] = []
    for entry in limits:
        if not isinstance(entry, dict):
            continue
        typ = str(entry.get("type") or "Unknown")
        req_cpu, req_mem = _cpu_mem_pair(
            entry.get("defaultRequest") or entry.get("default_request")
        )
        lim_cpu, lim_mem = _cpu_mem_pair(entry.get("default"))
        min_cpu, min_mem = _cpu_mem_pair(entry.get("min"))
        max_cpu, max_mem = _cpu_mem_pair(entry.get("max"))
        out.append(
            LimitRangeDefaults(
                type=typ,
                request_cpu=req_cpu,
                request_memory=req_mem,
                limit_cpu=lim_cpu,
                limit_memory=lim_mem,
                min_cpu=min_cpu,
                min_memory=min_mem,
                max_cpu=max_cpu,
                max_memory=max_mem,
            )
        )
    return out


def _limitrange_detail(lr: dict) -> str | None:
    defaults = _limitrange_defaults(lr)
    if not defaults:
        return None
    parts: list[str] = []
    for d in defaults:
        chunks = [d.type]
        if d.request_cpu or d.request_memory:
            chunks.append(f"req {d.request_cpu or '?'}/{d.request_memory or '?'}")
        if d.limit_cpu or d.limit_memory:
            chunks.append(f"lim {d.limit_cpu or '?'}/{d.limit_memory or '?'}")
        if d.min_cpu or d.min_memory:
            chunks.append(f"min {d.min_cpu or '?'}/{d.min_memory or '?'}")
        if d.max_cpu or d.max_memory:
            chunks.append(f"max {d.max_cpu or '?'}/{d.max_memory or '?'}")
        if len(chunks) == 1:
            chunks.append("no defaults")
        parts.append(" · ".join(chunks))
    return "; ".join(parts) if parts else None


def _group_all(kind: str, read: tuple[AccessState, Any, str | None] | None, detail_fn) -> ResourceGroup:
    """A namespace-wide group: list every item (no app-reference filter)."""
    if read is None:
        return ResourceGroup(kind=kind, state="unavailable", note="not supported by client")
    state, data, note = read
    if state != "ok":
        return ResourceGroup(kind=kind, state=state, note=note)
    items = [ResourceRef(kind=kind, name=_name(o), detail=detail_fn(o)) for o in (data or [])]
    if not items:
        return ResourceGroup(kind=kind, state="not_used")
    items.sort(key=lambda r: r.name)
    return ResourceGroup(kind=kind, state="ok", items=items)


def build_quota_group(read: tuple[AccessState, Any, str | None] | None) -> ResourceGroup:
    if read is None:
        return ResourceGroup(kind="ResourceQuota", state="unavailable", note="not supported by client")
    state, data, note = read
    if state != "ok":
        return ResourceGroup(kind="ResourceQuota", state=state, note=note)
    items: list[ResourceRef] = []
    for obj in data or []:
        items.append(
            ResourceRef(
                kind="ResourceQuota",
                name=_name(obj),
                detail=_quota_detail(obj),
                metrics=_quota_metrics(obj),
            )
        )
    if not items:
        return ResourceGroup(kind="ResourceQuota", state="not_used")
    items.sort(key=lambda r: r.name)
    return ResourceGroup(kind="ResourceQuota", state="ok", items=items)


def build_limitrange_group(read: tuple[AccessState, Any, str | None] | None) -> ResourceGroup:
    if read is None:
        return ResourceGroup(kind="LimitRange", state="unavailable", note="not supported by client")
    state, data, note = read
    if state != "ok":
        return ResourceGroup(kind="LimitRange", state=state, note=note)
    items: list[ResourceRef] = []
    for obj in data or []:
        items.append(
            ResourceRef(
                kind="LimitRange",
                name=_name(obj),
                detail=_limitrange_detail(obj),
                limit_defaults=_limitrange_defaults(obj),
            )
        )
    if not items:
        return ResourceGroup(kind="LimitRange", state="not_used")
    items.sort(key=lambda r: r.name)
    return ResourceGroup(kind="LimitRange", state="ok", items=items)


def _node_names_for_pods(matched_pods: list[dict]) -> list[str]:
    names: list[str] = []
    for pod in matched_pods or []:
        spec = pod.get("spec", {}) or {}
        node = _get(spec, "nodeName", "node_name")
        if node and node not in names:
            names.append(node)
    return names


def build_node_conditions(
    matched_pods: list[dict],
    read: tuple[AccessState, Any, str | None] | None,
) -> tuple[list[NodeCondition], AccessState]:
    """Node conditions for the nodes hosting the app's pods.

    Returns ``(conditions, state)``. On a denied/absent node read the list is
    empty and state reflects why.
    """
    if read is None:
        return [], "unavailable"
    state, data, note = read
    if state != "ok":
        return [], state

    wanted = set(_node_names_for_pods(matched_pods))
    by_name = {_name(n): n for n in (data or [])}
    out: list[NodeCondition] = []
    for name in sorted(wanted):
        node = by_name.get(name)
        if node is None:
            out.append(NodeCondition(name=name, ready=True, issues=["not found"]))
            continue
        ready = True
        issues: list[str] = []
        for cond in (node.get("status", {}) or {}).get("conditions", []) or []:
            ctype = cond.get("type")
            cstatus = cond.get("status")
            if ctype == "Ready":
                ready = cstatus == "True"
                if not ready:
                    issues.append("NotReady")
            elif ctype in _PRESSURE and cstatus == "True":
                issues.append(ctype)
        out.append(NodeCondition(name=name, ready=ready, issues=issues))
    return out, "ok"


def build_events(app_events: list[dict] | None, *, limit: int = 8) -> list[EventEntry]:
    """Map raw events to a newest-first, capped timeline."""
    entries: list[EventEntry] = []
    for ev in app_events or []:
        ts = _get(ev, "lastTimestamp", "last_timestamp", "eventTime", "event_time", "firstTimestamp", "first_timestamp")
        entries.append(
            EventEntry(
                reason=ev.get("reason", "") or "",
                message=(ev.get("message", "") or "")[:300],
                type=ev.get("type", "Normal") or "Normal",
                involved=(ev.get("involvedObject", {}) or ev.get("involved_object", {}) or {}).get("name"),
                timestamp=str(ts) if ts else None,
                count=int(ev.get("count", 1) or 1),
            )
        )
    entries.sort(key=lambda e: e.timestamp or "", reverse=True)
    return entries[:limit]
