"""AE2 — workload rollout status mapper (pure)."""

from __future__ import annotations

from typing import Any

from app.schemas.app_resources import RolloutInfo


def _int(d: dict, *keys: str) -> int:
    for key in keys:
        val = d.get(key)
        if val is not None:
            try:
                return int(val)
            except (TypeError, ValueError):
                return 0
    return 0


def build_rollout(workload_kind: str | None, workload: dict | None) -> RolloutInfo | None:
    """Map a Deployment/StatefulSet dict to :class:`RolloutInfo`.

    Returns ``None`` when there is no workload (e.g. bare pods / no owner).
    """
    if not workload:
        return None
    spec: dict[str, Any] = workload.get("spec", {}) or {}
    status: dict[str, Any] = workload.get("status", {}) or {}

    desired = _int(spec, "replicas")
    ready = _int(status, "readyReplicas", "ready_replicas")
    updated = _int(status, "updatedReplicas", "updated_replicas")
    available = _int(status, "availableReplicas", "available_replicas")

    if desired == 0:
        detail = "scaled to 0"
    elif updated and updated < desired:
        detail = f"rollout in progress ({updated}/{desired} updated)"
    elif ready >= desired:
        detail = f"{ready}/{desired} ready · up to date"
    else:
        detail = f"{ready}/{desired} ready"

    return RolloutInfo(
        kind=workload_kind,
        desired=desired,
        ready=ready,
        updated=updated,
        available=available,
        detail=detail,
    )
