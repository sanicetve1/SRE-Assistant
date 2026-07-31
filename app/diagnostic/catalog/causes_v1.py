"""Tier-1 cause matchers and operator action builders (D02)."""

from __future__ import annotations

from collections.abc import Callable

from app.diagnostic.catalog import CauseEntry
from app.diagnostic.types import (
    CauseId,
    InvestigationSnapshot,
    OperatorAction,
    WorkloadInfo,
)

ScoreFn = Callable[[InvestigationSnapshot], float]
# Score: -1.0 = ruled out, 0.0 = no signal, (0, 1] = support strength
ActionsFn = Callable[[InvestigationSnapshot], list[OperatorAction]]

_OC_KIND = {
    "deployment": "deploy",
    "statefulset": "sts",
    "deploymentconfig": "dc",
}


def _symptoms(snapshot: InvestigationSnapshot) -> set[str]:
    out: set[str] = set()
    for pod in snapshot.pods:
        out.update(pod.symptoms)
    return out


def _event_blob(snapshot: InvestigationSnapshot) -> str:
    parts: list[str] = []
    for ev in snapshot.events:
        parts.append(f"{ev.reason} {ev.message}")
    return " ".join(parts).lower()


def _score_scaled_to_zero(snapshot: InvestigationSnapshot) -> float:
    wl = snapshot.workload
    if wl is None or wl.desired is None:
        return 0.0
    if wl.desired == 0:
        return 0.95
    return -1.0


def _score_no_pods(snapshot: InvestigationSnapshot) -> float:
    if snapshot.pods:
        return -1.0
    wl = snapshot.workload
    if wl is not None and wl.desired == 0:
        # Prefer scaled_to_zero; keep weak signal only
        return 0.2
    if wl is not None and wl.desired is not None and wl.desired > 0:
        return 0.85
    # Unknown desired + empty pods — ambiguous
    return 0.4


def _score_config_key_missing(snapshot: InvestigationSnapshot) -> float:
    symptoms = _symptoms(snapshot)
    if "CreateContainerConfigError" in symptoms:
        return 0.96
    blob = _event_blob(snapshot)
    if "couldn't find key" in blob or "createcontainerconfigerror" in blob:
        return 0.94
    return 0.0


def _score_image_pull(snapshot: InvestigationSnapshot) -> float:
    symptoms = _symptoms(snapshot)
    if symptoms & {"ImagePullBackOff", "ErrImagePull"}:
        return 0.96
    blob = _event_blob(snapshot)
    if "imagepullbackoff" in blob or "errimagepull" in blob or "failed to pull image" in blob:
        return 0.9
    return 0.0


def _score_crash_loop(snapshot: InvestigationSnapshot) -> float:
    if "CrashLoopBackOff" in _symptoms(snapshot):
        # Prefer oom_killed when exit 137 present.
        if any(p.last_exit_code == 137 for p in snapshot.pods) or "OOMKilled" in _symptoms(
            snapshot
        ):
            return 0.75
        return 0.96
    if "crashloopbackoff" in _event_blob(snapshot):
        return 0.9
    # Non-zero exit without OOM — support crash classification weakly.
    for pod in snapshot.pods:
        code = pod.last_exit_code
        if code is not None and code not in {0, 137} and (pod.phase or "") in {
            "Running",
            "Failed",
        }:
            return 0.7
    return 0.0


def _score_readiness_failing(snapshot: InvestigationSnapshot) -> float:
    blob = _event_blob(snapshot)
    if "readiness probe failed" in blob:
        return 0.9
    for hop in snapshot.hops:
        if hop.hop == "container" and hop.status in {"fail", "warn"}:
            detail = (hop.detail or "").lower()
            if "readiness" in detail or "not ready" in detail:
                return 0.88
    running_not_ready = [
        p
        for p in snapshot.pods
        if (p.phase or "") == "Running" and p.ready is False
    ]
    if running_not_ready:
        return 0.88
    return 0.0


def _score_traffic_http_error(snapshot: InvestigationSnapshot) -> float:
    for hop in snapshot.hops:
        if hop.hop != "traffic":
            continue
        if hop.status in {"warn", "fail"}:
            detail = (hop.detail or "").lower()
            if any(
                token in detail
                for token in (
                    "http",
                    "500",
                    "502",
                    "503",
                    "504",
                    "error",
                    "timeout",
                    "refused",
                    "connection",
                )
            ):
                return 0.9
            return 0.7
    return 0.0


def _score_selector_mismatch(snapshot: InvestigationSnapshot) -> float:
    """Service selector matches no pods (explicit resources signal preferred)."""
    res = snapshot.resources or {}
    if res.get("selector_mismatch"):
        return 0.96
    # Legacy heuristic for chat seeds without resources payload.
    ep_fail = any(
        h.hop == "endpoints" and h.status == "fail" for h in snapshot.hops
    )
    if not ep_fail or not snapshot.pods:
        # Empty matched pods + endpoints fail + desired>0 often means mismatch.
        if ep_fail and not snapshot.pods:
            wl = snapshot.workload
            if wl is not None and wl.desired is not None and wl.desired > 0:
                return 0.7
        return 0.0
    for hop in snapshot.hops:
        if hop.hop == "endpoints":
            detail = (hop.detail or "").lower()
            if "selector" in detail and "mismatch" in detail:
                return 0.94
            if "not ready" in detail or "0 ready" in detail:
                if any(p.ready is False for p in snapshot.pods):
                    return 0.72
    if any(p.ready is False for p in snapshot.pods):
        return 0.0
    if any(_symptoms(snapshot)):
        return -1.0
    if all((p.phase or "") == "Running" for p in snapshot.pods):
        return 0.55
    return 0.0


def _score_route_not_admitted(snapshot: InvestigationSnapshot) -> float:
    res = snapshot.resources or {}
    if res.get("route_admitted") is False:
        return 0.95
    for hop in snapshot.hops:
        if hop.hop != "route":
            continue
        if hop.status in {"fail", "warn"}:
            detail = (hop.detail or "").lower()
            if "not admitted" in detail or "rejected" in detail or "hostalreadyclaimed" in detail:
                return 0.93
    return 0.0


def _score_port_mismatch(snapshot: InvestigationSnapshot) -> float:
    res = snapshot.resources or {}
    if res.get("port_mismatch"):
        # Prefer when endpoints/traffic fail with pods present.
        ep_bad = any(h.hop == "endpoints" and h.status in {"fail", "warn"} for h in snapshot.hops)
        traffic_bad = any(h.hop == "traffic" and h.status in {"fail", "warn"} for h in snapshot.hops)
        if ep_bad or traffic_bad or snapshot.pods:
            return 0.92
        return 0.8
    return 0.0


def _score_oom_killed(snapshot: InvestigationSnapshot) -> float:
    if "OOMKilled" in _symptoms(snapshot):
        return 0.96
    for pod in snapshot.pods:
        if pod.last_exit_code == 137:
            return 0.95
        if (pod.last_termination_reason or "") == "OOMKilled":
            return 0.95
    if "oomkilled" in _event_blob(snapshot) or "oom killed" in _event_blob(snapshot):
        return 0.9
    return 0.0


def _score_healthy(snapshot: InvestigationSnapshot) -> float:
    from app.diagnostic.walker import all_required_ok

    if all_required_ok(snapshot) and not any(
        h.status in {"fail", "warn"} for h in snapshot.hops
    ):
        return 1.0
    return -1.0


def _score_volume_mount_failed(snapshot: InvestigationSnapshot) -> float:
    blob = _event_blob(snapshot)
    if "failedmount" in blob.replace(" ", "") or "failed to mount" in blob:
        return 0.93
    if "FailedMount" in _symptoms(snapshot):
        return 0.95
    return 0.0


def _score_pod_unschedulable(snapshot: InvestigationSnapshot) -> float:
    if any((p.phase or "") == "Pending" for p in snapshot.pods):
        blob = _event_blob(snapshot)
        if "failedscheduling" in blob.replace(" ", "") or "unschedulable" in blob:
            score = 0.92
        elif "Pending" in _symptoms(snapshot) or "Unschedulable" in _symptoms(snapshot):
            score = 0.9
        else:
            score = 0.0
        plat = snapshot.platform
        if score > 0 and plat and plat.scheduling_headroom_low:
            return max(score, 0.94)
        return score
    return 0.0


def _score_route_missing(snapshot: InvestigationSnapshot) -> float:
    # Prefer route_not_admitted when admission explicitly failed.
    res = snapshot.resources or {}
    if res.get("route_admitted") is False:
        return 0.0
    for hop in snapshot.hops:
        if hop.hop == "route" and hop.status == "fail":
            detail = (hop.detail or "").lower()
            if "missing" in detail or "not found" in detail or "no route" in detail:
                return 0.9
            return 0.75
    return 0.0


def _oc_scale_kind(wl: WorkloadInfo | None) -> str:
    kind = (wl.kind or "Deployment").lower()
    return _OC_KIND.get(kind, "deploy")


def _actions_scaled_to_zero(snapshot: InvestigationSnapshot) -> list[OperatorAction]:
    wl = snapshot.workload
    name = (wl.name if wl else None) or snapshot.app
    oc_kind = _oc_scale_kind(wl)
    kind_label = (wl.kind if wl and wl.kind else "deployment").lower()
    return [
        OperatorAction(
            action=f"Scale {kind_label} up",
            command=f"oc scale {oc_kind}/{name} -n {snapshot.namespace} --replicas=2",
            reason="restore replicas if scaled to zero",
            risk="operator",
        )
    ]


def _actions_recreate_pods(snapshot: InvestigationSnapshot) -> list[OperatorAction]:
    return [
        OperatorAction(
            action="Recreate pods after fix",
            command=f"oc delete pod -n {snapshot.namespace} -l app={snapshot.app}",
            reason="recreate pods so the new config/image is applied",
            risk="operator",
        )
    ]


def _actions_none(_snapshot: InvestigationSnapshot) -> list[OperatorAction]:
    return []


def _actions_selector_mismatch(snapshot: InvestigationSnapshot) -> list[OperatorAction]:
    sel = (snapshot.resources or {}).get("service_selector") or {}
    sel_txt = ",".join(f"{k}={v}" for k, v in sorted(sel.items())) if sel else f"app={snapshot.app}"
    return [
        OperatorAction(
            action="Inspect service selector",
            command=f"oc get svc/{snapshot.app} -n {snapshot.namespace} -o yaml",
            reason="verify Service.spec.selector",
            risk="read-only",
        ),
        OperatorAction(
            action="List pods matching selector",
            command=f"oc get pods -n {snapshot.namespace} -l {sel_txt}",
            reason="confirm zero matching pods",
            risk="read-only",
        ),
    ]


def _actions_route_not_admitted(snapshot: InvestigationSnapshot) -> list[OperatorAction]:
    return [
        OperatorAction(
            action="Describe route admission",
            command=f"oc describe route/{snapshot.app} -n {snapshot.namespace}",
            reason="see router Admitted condition and message",
            risk="read-only",
        )
    ]


def _actions_port_mismatch(snapshot: InvestigationSnapshot) -> list[OperatorAction]:
    return [
        OperatorAction(
            action="Compare service and container ports",
            command=(
                f"oc get svc/{snapshot.app} -n {snapshot.namespace} -o jsonpath='{{.spec.ports}}' "
                f"&& oc get pods -n {snapshot.namespace} -l app={snapshot.app} "
                f"-o jsonpath='{{.items[*].spec.containers[*].ports}}'"
            ),
            reason="verify targetPort maps to a containerPort",
            risk="read-only",
        )
    ]


# (entry metadata without callables for registry) + score/actions maps
CAUSE_SCORES: dict[CauseId, ScoreFn] = {
    "scaled_to_zero": _score_scaled_to_zero,
    "no_pods": _score_no_pods,
    "config_key_missing": _score_config_key_missing,
    "image_pull": _score_image_pull,
    "crash_loop": _score_crash_loop,
    "readiness_failing": _score_readiness_failing,
    "traffic_http_error": _score_traffic_http_error,
    "selector_mismatch": _score_selector_mismatch,
    "healthy": _score_healthy,
    "oom_killed": _score_oom_killed,
    "volume_mount_failed": _score_volume_mount_failed,
    "pod_unschedulable": _score_pod_unschedulable,
    "route_missing": _score_route_missing,
    "route_not_admitted": _score_route_not_admitted,
    "port_mismatch": _score_port_mismatch,
}

CAUSE_ACTIONS: dict[CauseId, ActionsFn] = {
    "scaled_to_zero": _actions_scaled_to_zero,
    "no_pods": _actions_none,
    "config_key_missing": _actions_recreate_pods,
    "image_pull": _actions_recreate_pods,
    "crash_loop": _actions_recreate_pods,
    "readiness_failing": _actions_none,
    "traffic_http_error": _actions_none,
    "selector_mismatch": _actions_selector_mismatch,
    "healthy": _actions_none,
    "oom_killed": _actions_recreate_pods,
    "volume_mount_failed": _actions_none,
    "pod_unschedulable": _actions_none,
    "route_missing": _actions_none,
    "route_not_admitted": _actions_route_not_admitted,
    "port_mismatch": _actions_port_mismatch,
}

# Tie-break: more specific / actionable first
CAUSE_PRIORITY: tuple[CauseId, ...] = (
    "config_key_missing",
    "image_pull",
    "oom_killed",
    "crash_loop",
    "volume_mount_failed",
    "scaled_to_zero",
    "selector_mismatch",
    "port_mismatch",
    "route_not_admitted",
    "pod_unschedulable",
    "readiness_failing",
    "traffic_http_error",
    "route_missing",
    "no_pods",
    "healthy",
)

TIER1_ENTRIES: tuple[CauseEntry, ...] = (
    CauseEntry(id="scaled_to_zero", hop="workload", severity="medium", description="Desired replicas are 0"),
    CauseEntry(id="no_pods", hop="pods", severity="medium", description="No pods for selector"),
    CauseEntry(id="config_key_missing", hop="container", severity="high", description="ConfigMap/Secret key missing"),
    CauseEntry(id="image_pull", hop="container", severity="high", description="Image pull failure"),
    CauseEntry(id="crash_loop", hop="container", severity="high", description="CrashLoopBackOff"),
    CauseEntry(id="readiness_failing", hop="container", severity="medium", description="Readiness probe failing"),
    CauseEntry(id="traffic_http_error", hop="traffic", severity="medium", description="HTTP probe errors"),
    CauseEntry(id="selector_mismatch", hop="endpoints", severity="medium", description="Service selector matches no pods"),
    CauseEntry(id="healthy", hop="route", severity="info", description="No failing hop"),
    CauseEntry(id="oom_killed", hop="container", severity="high", description="Container OOMKilled"),
    CauseEntry(id="volume_mount_failed", hop="pods", severity="high", description="Volume mount failure"),
    CauseEntry(id="pod_unschedulable", hop="pods", severity="medium", description="Pod Pending / unschedulable"),
    CauseEntry(id="route_missing", hop="route", severity="medium", description="Route missing or misconfigured"),
    CauseEntry(id="route_not_admitted", hop="route", severity="high", description="Route rejected by ingress router"),
    CauseEntry(id="port_mismatch", hop="service", severity="medium", description="Service targetPort does not match containerPort"),
)

# Legacy playbook id → CauseId (fallback bridge)
PLAYBOOK_TO_CAUSE: dict[str, CauseId] = {
    "crash_loop_backoff": "crash_loop",
    "image_pull_backoff": "image_pull",
    "container_config_error": "config_key_missing",
    "no_pods_in_namespace": "no_pods",
    "app_unreachable_all_running": "readiness_failing",
    "healthy_no_failure": "healthy",
}
