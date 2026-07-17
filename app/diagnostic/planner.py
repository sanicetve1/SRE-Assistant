"""Probe planner — next discriminating tool when diagnosis incomplete."""

from __future__ import annotations

from app.diagnostic.types import InvestigationSnapshot, NextProbe
from app.diagnostic.walker import first_active_hop


def plan_next_probe(snapshot: InvestigationSnapshot) -> NextProbe | None:
    """Choose one read probe to resolve ambiguity."""
    hop, status = first_active_hop(snapshot)
    ns = snapshot.namespace
    app = snapshot.app

    # Endpoints failing / unknown with no pod inventory yet
    if hop in {"endpoints", "pods"} and not snapshot.pods:
        wl = snapshot.workload
        if wl is None or wl.desired is None:
            return NextProbe(
                tool="pods_list",
                args={"namespace": ns} if ns else {},
            )
        if wl.desired > 0:
            # Know scaled up but no pods — still list to confirm / get symptoms
            return NextProbe(
                tool="pods_list",
                args={"namespace": ns} if ns else {},
            )

    if hop == "workload" and (snapshot.workload is None or snapshot.workload.desired is None):
        return NextProbe(
            tool="resources_list",
            args={"kind": "Deployment", "namespace": ns} if ns else {"kind": "Deployment"},
        )

    if hop == "container" or (
        snapshot.pods
        and any(p.symptoms for p in snapshot.pods)
        and not snapshot.events
    ):
        return NextProbe(
            tool="events_list",
            args={"namespace": ns} if ns else {},
        )

    if status == "unknown" and hop:
        if hop in {"pods", "endpoints"}:
            return NextProbe(tool="pods_list", args={"namespace": ns} if ns else {})
        if hop == "workload":
            return NextProbe(
                tool="resources_list",
                args={"kind": "Deployment", "namespace": ns} if ns else {"kind": "Deployment"},
            )

    # Label hint for app-scoped follow-ups (args reserved for future label support)
    _ = app
    return None
