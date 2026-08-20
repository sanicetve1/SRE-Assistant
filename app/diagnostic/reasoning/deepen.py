"""Information-gain deepen planner (R4).

Chooses the next read probe by expected score swing among top hypotheses,
not by hop DFS order. Falls back to legacy ``plan_next_probe`` when no
discriminating gap is found.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.diagnostic.planner import plan_next_probe
from app.diagnostic.reasoning.findings import FindingStore
from app.diagnostic.reasoning.score import HypothesisScore
from app.diagnostic.types import InvestigationSnapshot, NextProbe


@dataclass(frozen=True)
class DeepenCandidate:
    tool: str
    args: dict
    gain: float
    cost: float
    reason: str

    @property
    def score(self) -> float:
        return self.gain / max(self.cost, 0.05)


def plan_deepen(
    snapshot: InvestigationSnapshot,
    *,
    findings: FindingStore,
    scores: list[HypothesisScore],
    open_hypotheses: list[str] | None = None,
) -> NextProbe | None:
    """Pick one deepen probe maximizing expected information gain / cost."""
    ns = snapshot.namespace
    candidates = _candidates(snapshot, findings, scores, open_hypotheses or [])
    if candidates:
        best = max(candidates, key=lambda c: (c.score, c.gain))
        return NextProbe(tool=best.tool, args=best.args)

    return plan_next_probe(snapshot)


def deepen_reason(
    snapshot: InvestigationSnapshot,
    *,
    findings: FindingStore,
    scores: list[HypothesisScore],
    open_hypotheses: list[str] | None = None,
) -> str | None:
    """Human-readable why this probe was chosen (for unresolved_questions)."""
    ns = snapshot.namespace
    _ = ns
    candidates = _candidates(snapshot, findings, scores, open_hypotheses or [])
    if not candidates:
        return None
    best = max(candidates, key=lambda c: (c.score, c.gain))
    return f"deepen:{best.tool} ({best.reason})"


def _candidates(
    snapshot: InvestigationSnapshot,
    findings: FindingStore,
    scores: list[HypothesisScore],
    open_hypotheses: list[str],
) -> list[DeepenCandidate]:
    ns = snapshot.namespace
    ns_args = {"namespace": ns} if ns else {}
    positives = [s for s in scores if s.score > 0]
    positives.sort(key=lambda s: s.score, reverse=True)
    top_ids = {s.id for s in positives[:4]}
    open_set = set(open_hypotheses) | top_ids
    competing = len(positives) >= 2 and (positives[0].score - positives[1].score) < 0.15

    out: list[DeepenCandidate] = []

    # Gap: no pod inventory while backends empty / unknown workload
    if not snapshot.pods:
        wl = snapshot.workload
        if wl is None or wl.desired is None or wl.desired > 0:
            gain = 0.95 if findings.has("F_ENDPOINTS_READY_ZERO") else 0.75
            out.append(
                DeepenCandidate(
                    tool="pods_list",
                    args=dict(ns_args),
                    gain=gain,
                    cost=0.2,
                    reason="pod inventory missing",
                )
            )

    # Gap: workload desired unknown
    if snapshot.workload is None or snapshot.workload.desired is None:
        out.append(
            DeepenCandidate(
                tool="resources_list",
                args={"kind": "Deployment", **ns_args} if ns else {"kind": "Deployment"},
                gain=0.85,
                cost=0.25,
                reason="workload desired unknown",
            )
        )

    # Gap: container-ish competition without events
    containerish = open_set & {
        "crash_loop",
        "image_pull",
        "readiness_failing",
        "config_key_missing",
        "oom_killed",
        "pod_unschedulable",
    }
    if (competing or containerish) and not snapshot.events:
        gain = 0.9 if competing and len(containerish) >= 2 else 0.7
        if findings.has("F_PODS_RUNNING_NOT_READY") and not findings.has(
            "F_PROBE_FAILURE_EVENTS"
        ):
            gain = max(gain, 0.88)
        if findings.has("F_PODS_CRASHING") or findings.has("F_PODS_IMAGE_PULL"):
            gain = max(gain, 0.8)
        out.append(
            DeepenCandidate(
                tool="events_list",
                args=dict(ns_args),
                gain=gain,
                cost=0.3,
                reason="discriminate container causes via events",
            )
        )

    # Gap: selector vs no_pods / readiness without explicit mismatch detail
    if (
        "selector_mismatch" in open_set
        and not (snapshot.resources or {}).get("selector_mismatch")
        and snapshot.pods
    ):
        out.append(
            DeepenCandidate(
                tool="pods_list",
                args=dict(ns_args),
                gain=0.55,
                cost=0.2,
                reason="confirm selector match set",
            )
        )

    # Gap: crash/pull declared weakly without events (confirm waiting reason)
    if (
        positives
        and positives[0].id in {"crash_loop", "image_pull", "config_key_missing"}
        and positives[0].score < 0.9
        and not snapshot.events
    ):
        out.append(
            DeepenCandidate(
                tool="events_list",
                args=dict(ns_args),
                gain=0.65,
                cost=0.3,
                reason="strengthen container cause with events",
            )
        )

    return out
