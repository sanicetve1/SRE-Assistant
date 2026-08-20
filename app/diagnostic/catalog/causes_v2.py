"""Tier-2 platform + medium cause matchers (PD1–PD2).

Scorers return 0.0 when ``snapshot.platform`` is absent unless the signal comes
from hops/events alone (``rollout_stuck``, strengthened medium causes live in
causes_v1 or here).
"""

from __future__ import annotations

from collections.abc import Callable

from app.diagnostic.catalog import CauseEntry
from app.diagnostic.types import (
    CauseId,
    InvestigationSnapshot,
    OperatorAction,
)

ScoreFn = Callable[[InvestigationSnapshot], float]
ActionsFn = Callable[[InvestigationSnapshot], list[OperatorAction]]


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


def _platform(snapshot: InvestigationSnapshot):
    return snapshot.platform


def _connectivity_degraded(snapshot: InvestigationSnapshot) -> bool:
    for hop in snapshot.hops:
        if hop.hop in {"traffic", "endpoints", "route", "service"} and hop.status in {
            "fail",
            "warn",
        }:
            return True
    return False


def _pods_look_healthy(snapshot: InvestigationSnapshot) -> bool:
    if not snapshot.pods:
        return False
    if any(_symptoms(snapshot)):
        return False
    return all((p.phase or "") == "Running" and p.ready is not False for p in snapshot.pods)


def _score_rollout_stuck(snapshot: InvestigationSnapshot) -> float:
    plat = _platform(snapshot)
    if plat and plat.rollout and plat.rollout.stuck:
        if plat.rollout.desired > 0:
            return 0.9
    wl = snapshot.workload
    if wl and wl.desired and wl.desired > 0 and wl.ready is not None:
        if wl.ready < wl.desired and _pods_look_healthy(snapshot):
            for hop in snapshot.hops:
                if hop.hop == "workload" and hop.status in {"warn", "fail"}:
                    return 0.88
            if plat is None:
                return 0.75
    return 0.0


def _score_resource_quota_exceeded(snapshot: InvestigationSnapshot) -> float:
    plat = _platform(snapshot)
    blob = _event_blob(snapshot)
    if "exceeded quota" in blob or "forbidden: exceeded quota" in blob:
        return 0.94
    if plat and plat.quota_exceeded:
        return 0.92
    if "failedcreate" in blob.replace(" ", "") and "quota" in blob:
        return 0.9
    if any((p.phase or "") == "Pending" for p in snapshot.pods) and "quota" in blob:
        return 0.85
    return 0.0


def _score_network_policy_blocked(snapshot: InvestigationSnapshot) -> float:
    plat = _platform(snapshot)
    if not plat or plat.network_policy_count == 0:
        return 0.0
    if not _connectivity_degraded(snapshot):
        return 0.0
    if not _pods_look_healthy(snapshot):
        return -1.0
    if plat.network_policy_isolated:
        return 0.88
    if _connectivity_degraded(snapshot):
        return 0.72
    return 0.0


def _score_pdb_blocks_disruption(snapshot: InvestigationSnapshot) -> float:
    plat = _platform(snapshot)
    blob = _event_blob(snapshot)
    if "disruption budget" in blob or "cannot evict" in blob:
        return 0.9
    if not plat or not plat.pdb_present:
        return 0.0
    wl = snapshot.workload
    if wl and wl.desired == 1 and wl.ready == 0 and wl.desired > 0:
        return 0.8
    if plat.rollout and plat.rollout.stuck and plat.pdb_present:
        return 0.78
    return 0.0


def _score_pvc_pending(snapshot: InvestigationSnapshot) -> float:
    plat = _platform(snapshot)
    blob = _event_blob(snapshot)
    if "persistentvolumeclaim" in blob and "pending" in blob:
        return 0.92
    if plat and plat.pvc_pending:
        return 0.96
    if "failedmount" in blob.replace(" ", "") or "waiting for a volume" in blob:
        return 0.85
    return 0.0


def _score_secret_key_missing(snapshot: InvestigationSnapshot) -> float:
    if "CreateContainerConfigError" in _symptoms(snapshot):
        blob = _event_blob(snapshot)
        if "secret" in blob:
            return 0.95
    plat = _platform(snapshot)
    if plat and plat.secret_key_missing:
        return 0.94
    blob = _event_blob(snapshot)
    if "couldn't find key" in blob and "secret" in blob:
        return 0.93
    return 0.0


def _score_route_tls_misconfigured(snapshot: InvestigationSnapshot) -> float:
    plat = _platform(snapshot)
    route_hop_bad = any(
        h.hop == "route" and h.status in {"fail", "warn"} for h in snapshot.hops
    )
    traffic_bad = any(
        h.hop == "traffic" and h.status in {"fail", "warn"} for h in snapshot.hops
    )
    if plat and plat.route_tls_insecure and (route_hop_bad or traffic_bad):
        return 0.88
    if plat and plat.route_tls_detail:
        low = plat.route_tls_detail.lower()
        if "no tls" in low and traffic_bad:
            return 0.85
    for hop in snapshot.hops:
        if hop.hop == "route" and hop.status in {"fail", "warn"}:
            detail = (hop.detail or "").lower()
            if "tls" in detail or "certificate" in detail:
                return 0.9
    return 0.0


def _score_service_account_forbidden(snapshot: InvestigationSnapshot) -> float:
    plat = _platform(snapshot)
    blob = _event_blob(snapshot)
    if "serviceaccount" in blob.replace(" ", "") and "forbidden" in blob:
        return 0.92
    if plat and plat.service_account_rbac_denied:
        return 0.88
    if plat and plat.service_account_no_bindings and _connectivity_degraded(snapshot):
        return 0.65
    return 0.0


def _score_image_pull_secret_missing(snapshot: InvestigationSnapshot) -> float:
    plat = _platform(snapshot)
    blob = _event_blob(snapshot)
    symptoms = _symptoms(snapshot)
    pull_fail = bool(
        symptoms & {"ImagePullBackOff", "ErrImagePull"}
        or "imagepullbackoff" in blob.replace(" ", "")
        or "errimagepull" in blob.replace(" ", "")
        or "failed to pull image" in blob
    )
    if plat and plat.image_pull_secret_missing and pull_fail:
        return 0.97
    if pull_fail and ("no basic auth" in blob or "pull access denied" in blob):
        return 0.9
    return 0.0


def _score_ingress_platform_degraded(snapshot: InvestigationSnapshot) -> float:
    """IG3 — shared ingress/router degradation with healthy app pods."""
    plat = _platform(snapshot)
    if not plat or not plat.ingress_degraded:
        return 0.0
    if not _connectivity_degraded(snapshot):
        return 0.0
    if not _pods_look_healthy(snapshot):
        return -1.0
    # Prefer when traffic/route fails while backends look fine.
    traffic_or_route = any(
        h.hop in {"traffic", "route"} and h.status in {"fail", "warn"}
        for h in snapshot.hops
    )
    if traffic_or_route:
        return 0.93
    return 0.82


def _actions_ingress_platform(snapshot: InvestigationSnapshot) -> list[OperatorAction]:
    return [
        OperatorAction(
            action="Inspect ingress ClusterOperator",
            command="oc get clusteroperator ingress -o yaml",
            reason="confirm operator Degraded/Available conditions",
            risk="read-only",
        ),
        OperatorAction(
            action="Inspect IngressControllers",
            command="oc get ingresscontroller -n openshift-ingress-operator -o wide",
            reason="check shard availability and desired vs available replicas",
            risk="read-only",
        ),
        OperatorAction(
            action="Inspect router pods",
            command="oc get pods -n openshift-ingress -o wide",
            reason="identify not-Ready router pods and recent restarts",
            risk="read-only",
        ),
    ]


def _actions_pull_secret(snapshot: InvestigationSnapshot) -> list[OperatorAction]:
    return [
        OperatorAction(
            action="Verify registry pull secret",
            command=f"oc get secret -n {snapshot.namespace} -o wide",
            reason="ensure dockerconfigjson pull secret exists and is referenced by the ServiceAccount/pod",
            risk="read-only",
        )
    ]


def _actions_describe(snapshot: InvestigationSnapshot, text: str) -> list[OperatorAction]:
    return [
        OperatorAction(
            action="Review platform configuration",
            command=f"oc get all -n {snapshot.namespace} -l app={snapshot.app}",
            reason=text,
            risk="read-only",
        )
    ]


CAUSE_SCORES: dict[CauseId, ScoreFn] = {
    "rollout_stuck": _score_rollout_stuck,
    "resource_quota_exceeded": _score_resource_quota_exceeded,
    "network_policy_blocked": _score_network_policy_blocked,
    "pdb_blocks_disruption": _score_pdb_blocks_disruption,
    "pvc_pending": _score_pvc_pending,
    "secret_key_missing": _score_secret_key_missing,
    "route_tls_misconfigured": _score_route_tls_misconfigured,
    "service_account_forbidden": _score_service_account_forbidden,
    "image_pull_secret_missing": _score_image_pull_secret_missing,
    "ingress_platform_degraded": _score_ingress_platform_degraded,
}

CAUSE_ACTIONS: dict[CauseId, ActionsFn] = {
    "rollout_stuck": lambda s: _actions_describe(
        s, "inspect rollout status and deployment conditions"
    ),
    "resource_quota_exceeded": lambda s: _actions_describe(
        s, "inspect ResourceQuota usage in the namespace"
    ),
    "network_policy_blocked": lambda s: _actions_describe(
        s, "review NetworkPolicy rules affecting pod traffic"
    ),
    "pdb_blocks_disruption": lambda s: _actions_describe(
        s, "review PodDisruptionBudget minAvailable/maxUnavailable"
    ),
    "pvc_pending": lambda s: _actions_describe(
        s, "inspect PVC phase and StorageClass provisioning"
    ),
    "secret_key_missing": lambda s: _actions_describe(
        s, "verify Secret keys referenced by the workload"
    ),
    "route_tls_misconfigured": lambda s: _actions_describe(
        s, "review Route TLS termination and certificate configuration"
    ),
    "service_account_forbidden": lambda s: _actions_describe(
        s, "verify ServiceAccount RoleBindings and SCC permissions"
    ),
    "image_pull_secret_missing": _actions_pull_secret,
    "ingress_platform_degraded": _actions_ingress_platform,
}

CAUSE_PRIORITY: tuple[CauseId, ...] = (
    "secret_key_missing",
    "image_pull_secret_missing",
    "config_key_missing",
    "resource_quota_exceeded",
    "pvc_pending",
    "ingress_platform_degraded",
    "rollout_stuck",
    "network_policy_blocked",
    "route_tls_misconfigured",
    "service_account_forbidden",
    "pdb_blocks_disruption",
)

TIER2_ENTRIES: tuple[CauseEntry, ...] = (
    CauseEntry(
        id="rollout_stuck",
        hop="workload",
        severity="medium",
        version=2,
        description="Rollout not completing despite running pods",
    ),
    CauseEntry(
        id="resource_quota_exceeded",
        hop="pods",
        severity="high",
        version=2,
        description="Namespace ResourceQuota exceeded",
    ),
    CauseEntry(
        id="network_policy_blocked",
        hop="traffic",
        severity="medium",
        version=2,
        description="NetworkPolicy may block traffic to pods",
    ),
    CauseEntry(
        id="pdb_blocks_disruption",
        hop="workload",
        severity="medium",
        version=2,
        description="PodDisruptionBudget prevents pod replacement",
    ),
    CauseEntry(
        id="pvc_pending",
        hop="pods",
        severity="high",
        version=2,
        description="PVC pending or volume not bound",
    ),
    CauseEntry(
        id="secret_key_missing",
        hop="container",
        severity="high",
        version=2,
        description="Secret key missing for container mount",
    ),
    CauseEntry(
        id="route_tls_misconfigured",
        hop="route",
        severity="medium",
        version=2,
        description="Route TLS termination misconfigured",
    ),
    CauseEntry(
        id="service_account_forbidden",
        hop="pods",
        severity="medium",
        version=2,
        description="ServiceAccount lacks required permissions",
    ),
    CauseEntry(
        id="image_pull_secret_missing",
        hop="container",
        severity="high",
        version=2,
        description="Private registry pull secret missing or invalid",
    ),
    CauseEntry(
        id="ingress_platform_degraded",
        hop="traffic",
        severity="high",
        version=2,
        description="Shared OpenShift ingress/router platform degraded",
    ),
)
