"""Score causes against a snapshot; pick winner or open hypotheses."""

from __future__ import annotations

from app.diagnostic.catalog.causes_v1 import CAUSE_ACTIONS, CAUSE_PRIORITY, CAUSE_SCORES
from app.diagnostic.types import (
    CauseId,
    EvidenceFact,
    InvestigationSnapshot,
    OperatorAction,
)


def complete_threshold() -> float:
    from app import config as app_config

    return float(getattr(app_config, "DIAGNOSTIC_MIN_CONFIDENCE", 0.85))


# Back-compat alias used by tests/engine
COMPLETE_THRESHOLD = 0.85


def score_all(
    snapshot: InvestigationSnapshot,
) -> tuple[dict[CauseId, float], list[CauseId]]:
    """Return scores and ruled_out (score < 0)."""
    scores: dict[CauseId, float] = {}
    ruled_out: list[CauseId] = []
    for cause_id, fn in CAUSE_SCORES.items():
        value = fn(snapshot)
        scores[cause_id] = value
        if value < 0:
            ruled_out.append(cause_id)
    return scores, ruled_out


def pick_winner(
    scores: dict[CauseId, float],
) -> tuple[CauseId | None, float, list[CauseId]]:
    """Pick best positive score; return (winner, confidence, open_hypotheses)."""
    positive = [(cid, sc) for cid, sc in scores.items() if sc > 0]
    if not positive:
        return None, 0.0, []

    def sort_key(item: tuple[CauseId, float]) -> tuple[float, int]:
        cid, sc = item
        try:
            prio = CAUSE_PRIORITY.index(cid)
        except ValueError:
            prio = 99
        return (sc, -prio)

    positive.sort(key=sort_key, reverse=True)
    winner, confidence = positive[0]
    # Near-ties become open hypotheses
    open_h = [
        cid
        for cid, sc in positive[1:]
        if sc >= complete_threshold() * 0.9 and abs(sc - confidence) < 0.08
    ]
    return winner, confidence, open_h


def evidence_for_cause(
    snapshot: InvestigationSnapshot, cause: CauseId | None
) -> list[EvidenceFact]:
    facts: list[EvidenceFact] = []
    if snapshot.workload:
        wl = snapshot.workload
        facts.append(
            EvidenceFact(
                ref="workload",
                fact=f"{wl.kind or 'Workload'} {wl.name or snapshot.app}: "
                f"{wl.ready if wl.ready is not None else '?'}/"
                f"{wl.desired if wl.desired is not None else '?'} ready",
            )
        )
    facts.append(
        EvidenceFact(ref="pods", fact=f"{len(snapshot.pods)} pod(s) in snapshot")
    )
    for hop in snapshot.hops:
        if hop.status in {"fail", "warn"}:
            facts.append(
                EvidenceFact(ref=f"hop:{hop.hop}", fact=f"{hop.hop}={hop.status}: {hop.detail}")
            )
    for pod in snapshot.pods[:5]:
        if pod.symptoms:
            facts.append(
                EvidenceFact(
                    ref=f"pod:{pod.name}",
                    fact=f"symptoms={','.join(pod.symptoms)}",
                )
            )
    if cause == "config_key_missing":
        for ev in snapshot.events:
            if "key" in (ev.message or "").lower() or "config" in (ev.message or "").lower():
                facts.append(EvidenceFact(ref="event", fact=ev.message[:200]))
    return facts[:12]


def actions_for(snapshot: InvestigationSnapshot, cause: CauseId | None) -> list[OperatorAction]:
    if not cause:
        return []
    builder = CAUSE_ACTIONS.get(cause)
    if not builder:
        return []
    return builder(snapshot)
