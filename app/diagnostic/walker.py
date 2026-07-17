"""Hop walk — find first active (fail/warn/unknown) hop; skip ok/n/a."""

from __future__ import annotations

from app.diagnostic.types import (
    HOP_ORDER,
    HopId,
    HopObservation,
    HopObsStatus,
    InvestigationSnapshot,
)


def hop_map(snapshot: InvestigationSnapshot) -> dict[HopId, HopObservation]:
    return {h.hop: h for h in snapshot.hops}


def first_active_hop(
    snapshot: InvestigationSnapshot,
) -> tuple[HopId | None, HopObsStatus | None]:
    """Return the first *observed* hop that is fail/warn/unknown.

    Hops not present in the snapshot are skipped (unobserved), not treated as
    failures — partial evidence from MCP/dashboard is normal.
    """
    by_hop = hop_map(snapshot)
    if not by_hop:
        return "pods", "unknown"

    for hop in HOP_ORDER:
        obs = by_hop.get(hop)
        if obs is None:
            continue
        if obs.status in {"fail", "warn", "unknown"}:
            return hop, obs.status
        # ok / n/a → skip
    return None, None


def all_required_ok(snapshot: InvestigationSnapshot) -> bool:
    """True when no observed hop is fail/warn/unknown."""
    active, _ = first_active_hop(snapshot)
    return active is None
