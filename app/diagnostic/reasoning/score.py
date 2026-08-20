"""Transparent contract scoring + decision policy (R1–R2)."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.diagnostic.reasoning.contracts import (
    CONTRACT_BY_ID,
    HypothesisContract,
    contracts_for_family,
)
from app.diagnostic.reasoning.findings import FindingStore
from app.diagnostic.reasoning.symptom import SymptomFamilyId
from app.diagnostic.types import CauseId, EvidenceFact, HopId
from app.diagnostic.walker import first_active_hop
from app.diagnostic.types import InvestigationSnapshot


@dataclass
class HypothesisScore:
    id: CauseId
    score: float
    prior: float = 0.0
    support_terms: list[str] = field(default_factory=list)
    weaken_terms: list[str] = field(default_factory=list)
    excluded_by: str | None = None
    layer: HopId | None = None


@dataclass
class ReasoningDecision:
    status: str  # complete | needs_probe | inconclusive
    root_cause: CauseId | None
    confidence: float
    open_hypotheses: list[CauseId]
    ruled_out: list[CauseId]
    scores: list[HypothesisScore]
    supporting: list[EvidenceFact]
    contradicting: list[EvidenceFact]
    unresolved: list[str]
    findings: list[str]
    symptom_family: SymptomFamilyId
    failing_hop: HopId | None


def score_contracts(
    *,
    family: SymptomFamilyId,
    findings: FindingStore,
    snapshot: InvestigationSnapshot,
) -> list[HypothesisScore]:
    if family == "healthy":
        return [HypothesisScore(id="healthy", score=0.95, prior=0.8, layer="route")]

    active = contracts_for_family(family)
    failing_hop, _ = first_active_hop(snapshot)
    results: list[HypothesisScore] = []

    for contract in active:
        results.append(_score_one(contract, findings, family, failing_hop))

    # Priority tie-break metadata used by decide()
    return results


def _score_one(
    contract: HypothesisContract,
    findings: FindingStore,
    family: SymptomFamilyId,
    failing_hop: HopId | None,
) -> HypothesisScore:
    prior = float(contract.priors.get(family, 0.0))
    hs = HypothesisScore(id=contract.id, score=0.0, prior=prior, layer=contract.layer)

    for ex in contract.exclude:
        if findings.has(ex):
            hs.score = -1.0
            hs.excluded_by = ex
            return hs

    if contract.requires_any and not any(findings.has(f) for f in contract.requires_any):
        hs.score = 0.0
        return hs

    raw = prior
    for clause in contract.support:
        f = findings.get(clause.finding)
        if f is None:
            continue
        term = clause.weight * f.confidence * f.reliability * f.freshness
        raw += term
        hs.support_terms.append(f"{clause.finding}+{term:.2f}")

    for clause in contract.weaken:
        f = findings.get(clause.finding)
        if f is None:
            continue
        term = clause.weight * f.confidence * f.reliability * f.freshness
        raw -= term
        hs.weaken_terms.append(f"{clause.finding}-{term:.2f}")

    # Layer consistency: prefer causes near the first broken hop band
    layer_mult = 1.0
    if failing_hop and contract.layer:
        if contract.layer == failing_hop:
            layer_mult = 1.0
        elif _adjacent(contract.layer, failing_hop):
            layer_mult = 0.97
        else:
            layer_mult = 0.90

    hs.score = max(0.0, min(1.0, raw * layer_mult))
    return hs


def _adjacent(a: HopId, b: HopId) -> bool:
    order = [
        "route",
        "traffic",
        "service",
        "endpoints",
        "workload",
        "pods",
        "container",
        "nodes",
    ]
    try:
        return abs(order.index(a) - order.index(b)) <= 2
    except ValueError:
        return False


def decide(
    *,
    family: SymptomFamilyId,
    scores: list[HypothesisScore],
    findings: FindingStore,
    snapshot: InvestigationSnapshot,
    t_declare: float = 0.85,
    t_compete: float = 0.60,
    gap: float = 0.15,
    t_weak: float = 0.55,
) -> ReasoningDecision:
    from app.diagnostic.catalog.causes_v1 import CAUSE_PRIORITY

    failing_hop, _ = first_active_hop(snapshot)
    ruled = [s.id for s in scores if s.score < 0]
    positives = [s for s in scores if s.score > 0]

    def sort_key(s: HypothesisScore) -> tuple[float, int]:
        try:
            prio = CAUSE_PRIORITY.index(s.id)  # type: ignore[arg-type]
        except ValueError:
            prio = 99
        return (s.score, -prio)

    positives.sort(key=sort_key, reverse=True)

    finding_ids = sorted(findings.ids())
    unresolved: list[str] = []

    if not positives:
        unresolved.append("no positive hypothesis scores")
        return ReasoningDecision(
            status="inconclusive",
            root_cause=None,
            confidence=0.0,
            open_hypotheses=[],
            ruled_out=ruled,
            scores=scores,
            supporting=[],
            contradicting=[],
            unresolved=unresolved,
            findings=finding_ids,
            symptom_family=family,
            failing_hop=failing_hop,
        )

    top = positives[0]
    second = positives[1] if len(positives) > 1 else None

    # Sparse evidence: deepen before declaring empty-pod causes
    if _needs_probe(snapshot, findings) and (
        top.id in {"no_pods", "selector_mismatch"} or not snapshot.pods
    ):
        return ReasoningDecision(
            status="needs_probe",
            root_cause=top.id,
            confidence=round(top.score, 4),
            open_hypotheses=[s.id for s in positives[:3]],
            ruled_out=ruled,
            scores=sorted(scores, key=lambda s: s.score, reverse=True),
            supporting=[],
            contradicting=[],
            unresolved=["missing discriminating evidence"],
            findings=finding_ids,
            symptom_family=family,
            failing_hop=failing_hop,
        )

    open_h: list[CauseId] = []
    status = "inconclusive"
    confidence = top.score
    root: CauseId | None = top.id

    if top.score >= t_declare and (second is None or (top.score - second.score) >= gap):
        status = "complete"
    elif (
        second
        and top.score >= t_compete
        and second.score >= t_compete
        and (top.score - second.score) < gap
    ):
        status = "complete"
        confidence = top.score * 0.9
        open_h = [second.id] + [
            s.id
            for s in positives[2:4]
            if s.score >= t_compete and abs(s.score - top.score) < gap
        ]
        unresolved.append(f"competing with {second.id}")
    elif top.score >= t_weak:
        if _needs_probe(snapshot, findings):
            status = "needs_probe"
            unresolved.append("missing discriminating evidence")
            open_h = [s.id for s in positives[:3]]
        else:
            status = "inconclusive"
            unresolved.append("confidence below declare threshold")
    else:
        status = "inconclusive"
        root = top.id if top.score > 0 else None
        unresolved.append("weak scores")

    supporting, contradicting = _evidence_split(top.id, findings, scores)
    return ReasoningDecision(
        status=status,
        root_cause=root,
        confidence=round(confidence, 4),
        open_hypotheses=open_h,
        ruled_out=ruled,
        scores=sorted(scores, key=lambda s: s.score, reverse=True),
        supporting=supporting,
        contradicting=contradicting,
        unresolved=unresolved,
        findings=finding_ids,
        symptom_family=family,
        failing_hop=failing_hop if root != "healthy" else None,
    )


def _needs_probe(snapshot: InvestigationSnapshot, findings: FindingStore) -> bool:
    # Empty pod inventory with unknown desired → list pods before declaring
    if findings.has("F_ENDPOINTS_READY_ZERO") and not snapshot.pods:
        wl = snapshot.workload
        if wl is None or wl.desired is None:
            return True
    if findings.has("F_NO_PODS") and (
        snapshot.workload is None or snapshot.workload.desired is None
    ):
        return True
    if (
        findings.has("F_PODS_RUNNING_NOT_READY")
        and not findings.has("F_PROBE_FAILURE_EVENTS")
        and not findings.has("F_SELECTOR_MISMATCH")
        and not snapshot.events
    ):
        return True
    return False


def _evidence_split(
    cause: CauseId,
    findings: FindingStore,
    scores: list[HypothesisScore],
) -> tuple[list[EvidenceFact], list[EvidenceFact]]:
    contract = CONTRACT_BY_ID.get(cause)
    supporting: list[EvidenceFact] = []
    contradicting: list[EvidenceFact] = []
    if contract:
        for clause in contract.support:
            f = findings.get(clause.finding)
            if f:
                supporting.append(
                    EvidenceFact(ref=f.id, fact=f.evidence or f.id)
                )
        for clause in contract.weaken:
            f = findings.get(clause.finding)
            if f:
                contradicting.append(
                    EvidenceFact(ref=f.id, fact=f.evidence or f.id)
                )
        for ex in contract.exclude:
            f = findings.get(ex)
            if f:
                contradicting.append(
                    EvidenceFact(ref=f.id, fact=f"excludes via {f.evidence or ex}")
                )
    # Also surface top competing weakeners
    for s in scores:
        if s.id == cause:
            for term in s.weaken_terms[:3]:
                contradicting.append(EvidenceFact(ref="weaken", fact=term))
            break
    return supporting[:8], contradicting[:6]
