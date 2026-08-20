"""Reasoning engine facade — snapshot → ReasoningDecision (R2–R5)."""

from __future__ import annotations

import logging

from app.diagnostic.reasoning.deepen import deepen_reason, plan_deepen
from app.diagnostic.reasoning.findings import compile_findings
from app.diagnostic.reasoning.score import ReasoningDecision, decide, score_contracts
from app.diagnostic.reasoning.symptom import detect_symptom_family
from app.diagnostic.scorer import actions_for, complete_threshold, evidence_for_cause
from app.diagnostic.types import Diagnosis, InvestigationSnapshot

logger = logging.getLogger(__name__)


def reason(snapshot: InvestigationSnapshot) -> Diagnosis:
    """Run Fact→Finding→Contract→Decision and map to Diagnosis."""
    family = detect_symptom_family(snapshot)
    findings = compile_findings(snapshot)
    scores = score_contracts(family=family, findings=findings, snapshot=snapshot)
    threshold = complete_threshold()
    decision = decide(
        family=family,
        scores=scores,
        findings=findings,
        snapshot=snapshot,
        t_declare=threshold,
    )

    probe = None
    if decision.status == "needs_probe" or (
        decision.status != "complete" and decision.confidence < threshold
    ):
        probe = plan_deepen(
            snapshot,
            findings=findings,
            scores=scores,
            open_hypotheses=list(decision.open_hypotheses),
        )
        if probe is not None:
            decision.status = "needs_probe"
            why = deepen_reason(
                snapshot,
                findings=findings,
                scores=scores,
                open_hypotheses=list(decision.open_hypotheses),
            )
            if why and why not in decision.unresolved:
                decision.unresolved.append(why)

    evidence = list(decision.supporting) or evidence_for_cause(snapshot, decision.root_cause)
    # Prefer structured supporting; append classic hop evidence for UI richness
    if decision.supporting:
        classic = evidence_for_cause(snapshot, decision.root_cause)
        seen = {e.fact for e in evidence}
        for e in classic:
            if e.fact not in seen:
                evidence.append(e)
                seen.add(e.fact)

    diag = Diagnosis(
        app=snapshot.app,
        namespace=snapshot.namespace,
        failing_hop=decision.failing_hop,
        root_cause=decision.root_cause,
        confidence=decision.confidence,
        summary=_summary(snapshot, decision),
        evidence=evidence[:12],
        ruled_out=decision.ruled_out,
        open_hypotheses=decision.open_hypotheses,
        next_probe=probe,
        operator_actions=actions_for(snapshot, decision.root_cause)
        if decision.root_cause and decision.root_cause != "healthy"
        else [],
        status=decision.status,  # type: ignore[arg-type]
        symptom_family=family,
        supporting_evidence=decision.supporting,
        contradicting_evidence=decision.contradicting,
        unresolved_questions=decision.unresolved,
        findings=decision.findings,
        hypothesis_scores=[
            {"id": s.id, "score": round(s.score, 4)}
            for s in decision.scores
            if s.score != 0
        ][:12],
        reasoning_engine=True,
    )
    return diag


def reason_shadow_compare(
    snapshot: InvestigationSnapshot,
    legacy: Diagnosis,
) -> None:
    """Log when reasoning would disagree with legacy (shadow mode)."""
    try:
        alt = reason(snapshot)
        if alt.root_cause != legacy.root_cause or abs(alt.confidence - legacy.confidence) > 0.08:
            logger.info(
                "reasoning shadow diverge app=%s/%s legacy=%s(%.2f) reason=%s(%.2f) family=%s findings=%s",
                snapshot.namespace,
                snapshot.app,
                legacy.root_cause,
                legacy.confidence,
                alt.root_cause,
                alt.confidence,
                alt.symptom_family,
                alt.findings,
            )
    except Exception:
        logger.exception("reasoning shadow compare failed")


def _summary(snapshot: InvestigationSnapshot, decision: ReasoningDecision) -> str:
    if decision.root_cause == "healthy":
        return f"App '{snapshot.app}' shows no failing hops"
    parts = [
        f"App '{snapshot.app}' in '{snapshot.namespace}':",
        f"root_cause={decision.root_cause}",
        f"(failing_hop={decision.failing_hop}",
        f"family={decision.symptom_family})",
    ]
    if decision.open_hypotheses:
        parts.append(f"also_consider={','.join(decision.open_hypotheses)}")
    return " ".join(parts)
