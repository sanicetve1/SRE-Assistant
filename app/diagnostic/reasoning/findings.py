"""Finding compilers — pure snapshot → typed findings (R0)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.diagnostic.types import InvestigationSnapshot

FindingId = Literal[
    "F_ROUTE_MISSING",
    "F_ROUTE_NOT_ADMITTED",
    "F_SERVICE_MISSING",
    "F_ENDPOINTS_READY_ZERO",
    "F_ENDPOINTS_NOT_READY_ONLY",
    "F_ENDPOINTS_READY_OK",
    "F_SELECTOR_MISMATCH",
    "F_PORT_MISMATCH",
    "F_NO_PODS",
    "F_SCALED_TO_ZERO",
    "F_PODS_PENDING",
    "F_PODS_CRASHING",
    "F_PODS_IMAGE_PULL",
    "F_PODS_CONFIG_ERROR",
    "F_PODS_RUNNING_NOT_READY",
    "F_PROBE_FAILURE_EVENTS",
    "F_OOM",
    "F_QUOTA_EXCEEDED",
    "F_ROLLOUT_IN_PROGRESS",
    "F_TRAFFIC_HTTP_5XX",
    "F_NETWORK_POLICY_ISOLATED",
    "F_ROLLOUT_STUCK",
]


@dataclass(frozen=True)
class Finding:
    id: FindingId
    severity: str = "medium"
    confidence: float = 1.0
    reliability: float = 0.9
    freshness: float = 1.0
    resources: tuple[str, ...] = ()
    evidence: str = ""
    fp_suppressed: bool = False


@dataclass
class FindingStore:
    items: list[Finding] = field(default_factory=list)

    def ids(self) -> set[FindingId]:
        return {f.id for f in self.items if not f.fp_suppressed}

    def get(self, fid: FindingId) -> Finding | None:
        for f in self.items:
            if f.id == fid and not f.fp_suppressed:
                return f
        return None

    def has(self, fid: FindingId) -> bool:
        return self.get(fid) is not None


def compile_findings(snapshot: InvestigationSnapshot) -> FindingStore:
    """Deterministic compilers from InvestigationSnapshot (+ resources/platform)."""
    store = FindingStore()
    res = snapshot.resources or {}
    hops = {h.hop: h for h in snapshot.hops}
    symptoms = set()
    for p in snapshot.pods:
        symptoms.update(p.symptoms)
    event_blob = " ".join(f"{e.reason} {e.message}" for e in snapshot.events).lower()

    route = hops.get("route")
    if route and route.status == "fail":
        detail_l = (route.detail or "").lower()
        if any(
            tok in detail_l
            for tok in ("missing", "no route", "not found", "absent", "does not exist")
        ):
            store.items.append(
                Finding(
                    id="F_ROUTE_MISSING",
                    severity="high",
                    reliability=0.95,
                    evidence=route.detail or "route missing",
                )
            )
    if res.get("route_admitted") is False or (
        route
        and route.status in {"fail", "warn"}
        and any(
            tok in (route.detail or "").lower()
            for tok in ("not admitted", "rejected", "hostalreadyclaimed", "noingress")
        )
    ):
        store.items.append(
            Finding(
                id="F_ROUTE_NOT_ADMITTED",
                severity="high",
                reliability=0.95,
                evidence=str(
                    res.get("route_admission_message")
                    or res.get("route_admission_reason")
                    or (route.detail if route else "not admitted")
                )[:240],
            )
        )

    service = hops.get("service")
    if service and service.status == "fail":
        store.items.append(
            Finding(
                id="F_SERVICE_MISSING",
                severity="high",
                reliability=0.95,
                evidence=service.detail or "service missing",
            )
        )

    ep = hops.get("endpoints")
    ready_zero = False
    not_ready_only = False
    if ep:
        detail = (ep.detail or "").lower()
        if ep.status in {"fail", "warn"}:
            if "0 ready" in detail or "no endpoints" in detail or "0 address" in detail:
                ready_zero = True
            if "not ready" in detail and ("0 ready" in detail or ep.status == "fail"):
                not_ready_only = True
        if ep.status == "ok" or ("ready" in detail and "0 ready" not in detail):
            if ep.status == "ok":
                store.items.append(
                    Finding(
                        id="F_ENDPOINTS_READY_OK",
                        severity="info",
                        reliability=0.9,
                        evidence=ep.detail or "endpoints ok",
                    )
                )

    if ready_zero:
        store.items.append(
            Finding(
                id="F_ENDPOINTS_READY_ZERO",
                severity="high",
                reliability=0.95,
                evidence=(ep.detail if ep else "0 ready endpoints")[:240],
            )
        )
    if not_ready_only or (
        ready_zero
        and snapshot.pods
        and any((p.phase or "") == "Running" and p.ready is False for p in snapshot.pods)
    ):
        store.items.append(
            Finding(
                id="F_ENDPOINTS_NOT_READY_ONLY",
                severity="high",
                reliability=0.9,
                evidence="ready=0 with not-ready / Running-not-Ready pods",
            )
        )

    if res.get("selector_mismatch") or (
        ep and "selector" in (ep.detail or "").lower() and "mismatch" in (ep.detail or "").lower()
    ):
        store.items.append(
            Finding(
                id="F_SELECTOR_MISMATCH",
                severity="high",
                reliability=0.96,
                evidence=str(res.get("selector_mismatch_detail") or (ep.detail if ep else ""))[:240],
            )
        )

    if res.get("port_mismatch"):
        store.items.append(
            Finding(
                id="F_PORT_MISMATCH",
                severity="high",
                reliability=0.92,
                evidence=str(res.get("port_mismatch_detail") or "port mismatch")[:240],
            )
        )

    wl = snapshot.workload
    if wl is not None and wl.desired == 0:
        store.items.append(
            Finding(
                id="F_SCALED_TO_ZERO",
                severity="high",
                reliability=0.98,
                evidence=f"desired=0 ({wl.kind or 'workload'} {wl.name or ''})",
            )
        )

    if not snapshot.pods:
        store.items.append(
            Finding(
                id="F_NO_PODS",
                severity="high",
                reliability=0.9,
                evidence="no pods in snapshot",
            )
        )

    if any((p.phase or "") == "Pending" or "Pending" in p.symptoms for p in snapshot.pods):
        store.items.append(
            Finding(
                id="F_PODS_PENDING",
                severity="high",
                reliability=0.92,
                evidence="pod Pending / unschedulable",
            )
        )
    if symptoms & {"CrashLoopBackOff"} or "crashloopbackoff" in event_blob:
        store.items.append(
            Finding(
                id="F_PODS_CRASHING",
                severity="high",
                reliability=0.96,
                evidence="CrashLoopBackOff",
            )
        )
    elif any(
        "crashloop" in (h.detail or "").lower()
        for h in snapshot.hops
        if h.hop in {"pods", "container"}
    ):
        store.items.append(
            Finding(
                id="F_PODS_CRASHING",
                severity="high",
                reliability=0.9,
                evidence="CrashLoop indicated on pod/container hop",
            )
        )
    if symptoms & {"ImagePullBackOff", "ErrImagePull"} or "imagepull" in event_blob:
        store.items.append(
            Finding(
                id="F_PODS_IMAGE_PULL",
                severity="high",
                reliability=0.96,
                evidence="ImagePullBackOff / ErrImagePull",
            )
        )
    elif any(
        tok in (h.detail or "").lower()
        for h in snapshot.hops
        if h.hop in {"pods", "container"}
        for tok in ("imagepull", "errimagepull", "failed to pull")
    ):
        store.items.append(
            Finding(
                id="F_PODS_IMAGE_PULL",
                severity="high",
                reliability=0.9,
                evidence="Image pull failure indicated on hop",
            )
        )
    if (
        "CreateContainerConfigError" in symptoms
        or "couldn't find key" in event_blob
        or "createcontainerconfigerror" in event_blob
    ):
        store.items.append(
            Finding(
                id="F_PODS_CONFIG_ERROR",
                severity="high",
                reliability=0.96,
                evidence="CreateContainerConfigError / missing key",
            )
        )

    running_not_ready = [
        p for p in snapshot.pods if (p.phase or "") == "Running" and p.ready is False
    ]
    if running_not_ready and not (symptoms & {"CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull"}):
        store.items.append(
            Finding(
                id="F_PODS_RUNNING_NOT_READY",
                severity="high",
                reliability=0.9,
                evidence=f"{len(running_not_ready)} Running but not Ready",
                resources=tuple(p.name for p in running_not_ready[:5]),
            )
        )

    if "readiness probe failed" in event_blob or "unhealthy" in event_blob:
        store.items.append(
            Finding(
                id="F_PROBE_FAILURE_EVENTS",
                severity="medium",
                reliability=0.85,
                evidence="readiness/unhealthy probe events",
            )
        )

    if "OOMKilled" in symptoms or any(p.last_exit_code == 137 for p in snapshot.pods):
        store.items.append(
            Finding(
                id="F_OOM",
                severity="high",
                reliability=0.95,
                evidence="OOMKilled / exit 137",
            )
        )

    plat = snapshot.platform
    if (plat and plat.quota_exceeded) or "exceeded quota" in event_blob:
        store.items.append(
            Finding(
                id="F_QUOTA_EXCEEDED",
                severity="high",
                reliability=0.94,
                evidence=(plat.quota_detail if plat and plat.quota_detail else "quota exceeded")[:240],
            )
        )
    if plat and plat.rollout and plat.rollout.stuck:
        store.items.append(
            Finding(
                id="F_ROLLOUT_STUCK",
                severity="medium",
                reliability=0.9,
                evidence=plat.rollout.detail or "rollout stuck",
            )
        )
    # Soft FP: progress toward ready but not there yet
    if (
        wl
        and wl.desired
        and wl.desired > 0
        and wl.ready is not None
        and 0 < wl.ready < wl.desired
        and running_not_ready
    ):
        store.items.append(
            Finding(
                id="F_ROLLOUT_IN_PROGRESS",
                severity="medium",
                reliability=0.7,
                evidence=f"ready {wl.ready}/{wl.desired}",
                fp_suppressed=False,
            )
        )

    traffic = hops.get("traffic")
    if traffic and traffic.status in {"fail", "warn"}:
        detail = (traffic.detail or "").lower()
        if any(t in detail for t in ("503", "502", "500", "504", "http", "timeout", "error")):
            store.items.append(
                Finding(
                    id="F_TRAFFIC_HTTP_5XX",
                    severity="high",
                    reliability=0.9,
                    evidence=traffic.detail or "traffic http error",
                )
            )

    if plat and plat.network_policy_isolated:
        store.items.append(
            Finding(
                id="F_NETWORK_POLICY_ISOLATED",
                severity="medium",
                reliability=0.75,
                evidence="network policy isolation signal",
            )
        )

    _apply_fp_guards(store)
    return store


def _apply_fp_guards(store: FindingStore) -> None:
    """Downgrade / suppress findings that are expected or harmless."""
    ids = {f.id for f in store.items}
    if "F_ENDPOINTS_READY_OK" in ids and "F_ENDPOINTS_READY_ZERO" in ids:
        store.items = [f for f in store.items if f.id != "F_ENDPOINTS_READY_ZERO"]

    # During rollout, do not treat readiness as a hard-only story — weaken via contract.
    # (Finding stays; contracts apply weaken weight.)
    _ = ids
