"""Diagnostic engine facade — diagnose(snapshot) → Diagnosis (D02 + R2)."""

from __future__ import annotations

import logging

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

logger = logging.getLogger(__name__)


def _reasoning_mode() -> str:
    from app import config as app_config

    mode = str(getattr(app_config, "DIAGNOSTIC_REASONING", "off") or "off").lower()
    if mode in {"off", "shadow", "on"}:
        return mode
    return "off"


def diagnose(snapshot: InvestigationSnapshot) -> Diagnosis:
    """Deterministic root-cause assessment from a normalized snapshot.

    No MCP/LLM calls — pure function for fixtures and later graph wiring.
    When ``DIAGNOSTIC_REASONING=on``, prefer the Fact→Finding→Contract path when
    it reaches a supported verdict; otherwise fall back to legacy scorers so
    causes without contracts keep working.
    When ``shadow``, returns legacy but logs divergences.
    """
    mode = _reasoning_mode()
    legacy = _diagnose_legacy(snapshot)

    if mode == "off":
        return legacy

    try:
        from app.diagnostic.reasoning.engine import reason, reason_shadow_compare

        reasoned = reason(snapshot)
    except Exception:
        logger.exception("reasoning engine failed; using legacy diagnose")
        return legacy

    if mode == "shadow":
        reason_shadow_compare(snapshot, legacy)
        return legacy

    # mode == on — hybrid
    if _prefer_reasoned(reasoned, legacy):
        return reasoned

    # Legacy wins: still attach reasoning breadcrumbs for UI/debug
    return _merge_reasoning_breadcrumbs(legacy, reasoned)


def _prefer_reasoned(reasoned: Diagnosis, legacy: Diagnosis) -> bool:
    """Use reasoner when it has a real supported declare/compete/probe."""
    if not reasoned.reasoning_engine:
        return False
    if reasoned.status == "needs_probe" and reasoned.next_probe is not None:
        return True
    if reasoned.status != "complete" or not reasoned.root_cause:
        return False
    if reasoned.root_cause == "healthy":
        return legacy.root_cause == "healthy" or legacy.root_cause is None
    # Require at least one supporting finding/evidence so empty contracts don't steal
    if reasoned.supporting_evidence or (
        reasoned.findings and reasoned.confidence >= complete_threshold()
    ):
        # If legacy knows a cause the reasoner has no contract for, keep legacy
        if (
            legacy.status == "complete"
            and legacy.root_cause
            and legacy.root_cause != reasoned.root_cause
            and legacy.root_cause not in _CONTRACTED_CAUSES
            and legacy.confidence >= complete_threshold()
        ):
            return False
        return True
    return False


_CONTRACTED_CAUSES = frozenset(
    {
        "route_missing",
        "route_not_admitted",
        "selector_mismatch",
        "port_mismatch",
        "scaled_to_zero",
        "no_pods",
        "pod_unschedulable",
        "resource_quota_exceeded",
        "image_pull",
        "crash_loop",
        "oom_killed",
        "config_key_missing",
        "readiness_failing",
        "traffic_http_error",
        "network_policy_blocked",
        "rollout_stuck",
        "healthy",
    }
)


def _merge_reasoning_breadcrumbs(legacy: Diagnosis, reasoned: Diagnosis) -> Diagnosis:
    return legacy.model_copy(
        update={
            "symptom_family": reasoned.symptom_family,
            "findings": reasoned.findings,
            "hypothesis_scores": reasoned.hypothesis_scores,
            "unresolved_questions": list(reasoned.unresolved_questions)
            + ([f"reasoner_suggested={reasoned.root_cause}"] if reasoned.root_cause else []),
            "reasoning_engine": False,
        }
    )


def _diagnose_legacy(snapshot: InvestigationSnapshot) -> Diagnosis:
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
