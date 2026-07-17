"""AE2 — free per-pod capacity data (requests/limits, restarts, OOM).

Pure mappers over pod dicts the scanner already fetched. No cluster reads.
Handles both ``to_dict()`` snake_case (``container_statuses``, ``restart_count``,
``last_state``, ``node_name``) and camelCase used by mocks / raw JSON.
"""

from __future__ import annotations

from typing import Any

from app.schemas.app_resources import ContainerResources, PodMetrics


def _get(d: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(d, dict):
        return default
    for key in keys:
        val = d.get(key)
        if val is not None:
            return val
    return default


def _container_statuses(pod: dict) -> list[dict]:
    status = pod.get("status", {}) or {}
    return status.get("containerStatuses") or status.get("container_statuses") or []


def _pod_ready(pod: dict) -> bool:
    for cond in (pod.get("status", {}) or {}).get("conditions", []) or []:
        if cond.get("type") == "Ready":
            return cond.get("status") == "True"
    return False


def _resources_from_spec(container: dict) -> ContainerResources:
    res = _get(container, "resources", default={}) or {}
    requests = _get(res, "requests", default={}) or {}
    limits = _get(res, "limits", default={}) or {}
    return ContainerResources(
        name=_get(container, "name", default="") or "",
        cpu_request=requests.get("cpu"),
        cpu_limit=limits.get("cpu"),
        mem_request=requests.get("memory"),
        mem_limit=limits.get("memory"),
    )


def _apply_status(cr: ContainerResources, cs: dict) -> None:
    cr.restarts = int(_get(cs, "restartCount", "restart_count", default=0) or 0)
    last = _get(cs, "lastState", "last_state", default={}) or {}
    terminated = last.get("terminated") or {}
    if terminated:
        reason = terminated.get("reason")
        exit_code = _get(terminated, "exitCode", "exit_code")
        if reason:
            cr.last_terminated = (
                f"{reason} (exit {exit_code})" if exit_code is not None else str(reason)
            )


def build_pod_metrics(pod: dict) -> PodMetrics:
    """Map a pod dict to :class:`PodMetrics` (no live usage yet)."""
    meta = pod.get("metadata", {}) or {}
    spec = pod.get("spec", {}) or {}
    status = pod.get("status", {}) or {}

    by_name: dict[str, ContainerResources] = {}
    order: list[str] = []
    for container in spec.get("containers", []) or []:
        cr = _resources_from_spec(container)
        by_name[cr.name] = cr
        order.append(cr.name)

    for cs in _container_statuses(pod):
        name = cs.get("name", "") or ""
        cr = by_name.get(name)
        if cr is None:
            cr = ContainerResources(name=name)
            by_name[name] = cr
            order.append(name)
        _apply_status(cr, cs)

    return PodMetrics(
        name=meta.get("name", "") or "",
        phase=status.get("phase", "Unknown") or "Unknown",
        ready=_pod_ready(pod),
        node=_get(spec, "nodeName", "node_name"),
        containers=[by_name[n] for n in order],
    )
