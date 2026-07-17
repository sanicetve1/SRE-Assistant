"""Diagnostic engine facade — diagnose(snapshot) → Diagnosis (D02)."""

from __future__ import annotations

from app.diagnostic.planner import plan_next_probe
from app.diagnostic.scorer import (
    actions_for,
    complete_threshold,
    evidence_for_cause,
    pick_winner,
    score_all,
)
from app.diagnostic.types import Diagnosis, InvestigationSnapshot
from app.diagnostic.walker import first_active_hop


def diagnose(snapshot: InvestigationSnapshot) -> Diagnosis:
    """Deterministic root-cause assessment from a normalized snapshot.

    No MCP/LLM calls — pure function for fixtures and later graph wiring.
    """
    threshold = complete_threshold()
    base = Diagnosis(
        app=snapshot.app,
        namespace=snapshot.namespace,
        status="inconclusive",
    )

    if not snapshot.app or not snapshot.namespace:
        base.summary = "Snapshot missing app or namespace"
        return base

    failing_hop, _ = first_active_hop(snapshot)
    scores, ruled_out = score_all(snapshot)
    winner, confidence, open_h = pick_winner(scores)

    base.failing_hop = failing_hop
    base.ruled_out = ruled_out
    base.open_hypotheses = open_h
    base.evidence = evidence_for_cause(snapshot, winner)

    # Healthy path
    if winner == "healthy" and confidence >= threshold:
        base.root_cause = "healthy"
        base.confidence = confidence
        base.status = "complete"
        base.summary = f"App '{snapshot.app}' shows no failing hops"
        base.failing_hop = None
        base.operator_actions = []
        return base

    if winner and confidence >= threshold and winner != "healthy":
        base.root_cause = winner
        base.confidence = confidence
        base.status = "complete"
        base.summary = _summary(snapshot, winner, failing_hop)
        base.operator_actions = actions_for(snapshot, winner)
        return base

    # Ambiguous / weak — ask for a probe when possible
    probe = plan_next_probe(snapshot)
    if probe is not None:
        base.root_cause = winner
        base.confidence = confidence
        base.status = "needs_probe"
        base.next_probe = probe
        base.open_hypotheses = [
            cid for cid, sc in scores.items() if sc > 0 and cid != "healthy"
        ][:5]
        base.summary = (
            f"Incomplete evidence at hop={failing_hop}; "
            f"next probe {probe.tool}"
        )
        return base

    # No probe available — return best effort or inconclusive
    if winner and winner != "healthy":
        base.root_cause = winner
        base.confidence = confidence
        base.status = "inconclusive" if confidence < threshold else "complete"
        base.summary = _summary(snapshot, winner, failing_hop)
        base.operator_actions = actions_for(snapshot, winner)
        return base

    base.status = "inconclusive"
    base.summary = f"Could not determine root cause (hop={failing_hop})"
    return base


def _summary(
    snapshot: InvestigationSnapshot,
    cause: str,
    failing_hop: str | None,
) -> str:
    return (
        f"App '{snapshot.app}' in '{snapshot.namespace}': "
        f"root_cause={cause} (failing_hop={failing_hop})"
    )
