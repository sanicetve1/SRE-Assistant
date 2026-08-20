"""Score causes against a snapshot; pick winner or open hypotheses."""

from __future__ import annotations

from app.diagnostic.catalog.causes_v1 import (
    CAUSE_ACTIONS as CAUSE_ACTIONS_V1,
    CAUSE_PRIORITY as CAUSE_PRIORITY_V1,
    CAUSE_SCORES as CAUSE_SCORES_V1,
)
from app.diagnostic.types import (
    CauseId,
    EvidenceFact,
    InvestigationSnapshot,
    OperatorAction,
)
from app.diagnostic.walker import first_active_hop


def complete_threshold() -> float:
    from app import config as app_config

    return float(getattr(app_config, "DIAGNOSTIC_MIN_CONFIDENCE", 0.85))


# Back-compat alias used by tests/engine
COMPLETE_THRESHOLD = 0.85


def _platform_causes_enabled() -> bool:
    from app import config as app_config

    return bool(getattr(app_config, "DIAGNOSTIC_PLATFORM_CAUSES", False))


def _merged_maps() -> tuple[
    dict[CauseId, object],
    dict[CauseId, object],
    tuple[CauseId, ...],
]:
    scores: dict[CauseId, object] = dict(CAUSE_SCORES_V1)
    actions: dict[CauseId, object] = dict(CAUSE_ACTIONS_V1)
    priority: list[CauseId] = list(CAUSE_PRIORITY_V1)
    if _platform_causes_enabled():
        from app.diagnostic.catalog.causes_v2 import (
            CAUSE_ACTIONS as CAUSE_ACTIONS_V2,
            CAUSE_PRIORITY as CAUSE_PRIORITY_V2,
            CAUSE_SCORES as CAUSE_SCORES_V2,
        )

        scores.update(CAUSE_SCORES_V2)
        actions.update(CAUSE_ACTIONS_V2)
        for cid in CAUSE_PRIORITY_V2:
            if cid not in priority:
                priority.insert(0, cid)
    return scores, actions, tuple(priority)


def _platform_pass_active(snapshot: InvestigationSnapshot) -> bool:
    """PD3: run Tier-2 scorers when connectivity fails but pods look healthy."""
    if not _platform_causes_enabled():
        return False
    if snapshot.platform is None:
        return False
    active_hop, _ = first_active_hop(snapshot)
    if active_hop not in {"traffic", "endpoints", "route", "service", "workload"}:
        return False
    if active_hop == "workload":
        plat = snapshot.platform
        return bool(plat.rollout and plat.rollout.stuck)
    return _pods_look_healthy(snapshot)


def _pods_look_healthy(snapshot: InvestigationSnapshot) -> bool:
    if not snapshot.pods:
        return False
    symptoms: set[str] = set()
    for pod in snapshot.pods:
        symptoms.update(pod.symptoms)
    if symptoms:
        return False
    return all((p.phase or "") == "Running" and p.ready is not False for p in snapshot.pods)


def score_all(
    snapshot: InvestigationSnapshot,
) -> tuple[dict[CauseId, float], list[CauseId]]:
    """Return scores and ruled_out (score < 0)."""
    cause_scores, _, priority = _merged_maps()
    scores: dict[CauseId, float] = {}
    ruled_out: list[CauseId] = []
    platform_pass = _platform_pass_active(snapshot)

    for cause_id, fn in cause_scores.items():
        value = float(fn(snapshot))  # type: ignore[operator]
        scores[cause_id] = value
        if value < 0:
            ruled_out.append(cause_id)

    if platform_pass and snapshot.platform is not None:
        traffic = scores.get("traffic_http_error", 0.0)
        if traffic > 0:
            plat_best = max(
                scores.get("network_policy_blocked", 0.0),
                scores.get("route_tls_misconfigured", 0.0),
                scores.get("service_account_forbidden", 0.0),
                scores.get("ingress_platform_degraded", 0.0),
            )
            if plat_best >= traffic * 0.95:
                scores["traffic_http_error"] = traffic * 0.7

    # Unused but keeps import side-effect for future catalog introspection
    _ = priority
    return scores, ruled_out


def pick_winner(
    scores: dict[CauseId, float],
) -> tuple[CauseId | None, float, list[CauseId]]:
    """Pick best positive score; return (winner, confidence, open_hypotheses)."""
    _, _, priority = _merged_maps()
    positive = [(cid, sc) for cid, sc in scores.items() if sc > 0]
    if not positive:
        return None, 0.0, []

    def sort_key(item: tuple[CauseId, float]) -> tuple[float, int]:
        cid, sc = item
        try:
            prio = priority.index(cid)
        except ValueError:
            prio = 99
        return (sc, -prio)

    positive.sort(key=sort_key, reverse=True)
    winner, confidence = positive[0]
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
    if snapshot.platform and snapshot.platform.rollout and snapshot.platform.rollout.detail:
        facts.append(
            EvidenceFact(ref="platform:rollout", fact=snapshot.platform.rollout.detail)
        )
    if snapshot.platform and snapshot.platform.quota_exceeded:
        facts.append(EvidenceFact(ref="platform:quota", fact="ResourceQuota exceeded"))
    if cause == "config_key_missing":
        for ev in snapshot.events:
            if "key" in (ev.message or "").lower() or "config" in (ev.message or "").lower():
                facts.append(EvidenceFact(ref="event", fact=ev.message[:200]))
    res = snapshot.resources or {}
    if cause == "selector_mismatch" and res.get("selector_mismatch_detail"):
        facts.append(EvidenceFact(ref="selector", fact=str(res["selector_mismatch_detail"])[:240]))
    if cause == "route_not_admitted":
        msg = res.get("route_admission_message") or res.get("route_admission_reason")
        if msg:
            facts.append(EvidenceFact(ref="route:admission", fact=str(msg)[:240]))
    if cause == "port_mismatch" and res.get("port_mismatch_detail"):
        facts.append(EvidenceFact(ref="ports", fact=str(res["port_mismatch_detail"])[:240]))
    if cause == "oom_killed":
        for pod in snapshot.pods[:5]:
            if pod.last_exit_code is not None or pod.last_termination_reason:
                facts.append(
                    EvidenceFact(
                        ref=f"pod:{pod.name}:exit",
                        fact=(
                            f"exit={pod.last_exit_code} "
                            f"reason={pod.last_termination_reason or '?'}"
                        ),
                    )
                )
    return facts[:12]


def actions_for(snapshot: InvestigationSnapshot, cause: CauseId | None) -> list[OperatorAction]:
    if not cause:
        return []
    _, cause_actions, _ = _merged_maps()
    builder = cause_actions.get(cause)
    if not builder:
        return []
    return builder(snapshot)  # type: ignore[return-value]
