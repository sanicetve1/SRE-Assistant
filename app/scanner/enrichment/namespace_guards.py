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
    NodeCondition,
    ResourceGroup,
    ResourceRef,
)

_PRESSURE = {"MemoryPressure", "DiskPressure", "PIDPressure", "NetworkUnavailable"}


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


def _quota_detail(quota: dict) -> str | None:
    status = quota.get("status", {}) or {}
    hard = status.get("hard") or (quota.get("spec", {}) or {}).get("hard") or {}
    used = status.get("used") or {}
    keys = ["requests.cpu", "requests.memory", "limits.cpu", "limits.memory", "pods"]
    parts = []
    for k in keys:
        if k in hard:
            u = used.get(k)
            parts.append(f"{k}={u}/{hard[k]}" if u is not None else f"{k}={hard[k]}")
        if len(parts) >= 3:
            break
    return " · ".join(parts) if parts else None


def _limitrange_detail(lr: dict) -> str | None:
    limits = (lr.get("spec", {}) or {}).get("limits", []) or []
    types = [l.get("type") for l in limits if l.get("type")]
    return ", ".join(types) if types else None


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
    return _group_all("ResourceQuota", read, _quota_detail)


def build_limitrange_group(read: tuple[AccessState, Any, str | None] | None) -> ResourceGroup:
    return _group_all("LimitRange", read, _limitrange_detail)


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
