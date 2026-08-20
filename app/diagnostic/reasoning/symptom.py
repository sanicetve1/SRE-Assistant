"""Symptom family detection — selects priors + which contracts are active."""

from __future__ import annotations

from typing import Literal

from app.diagnostic.types import InvestigationSnapshot

SymptomFamilyId = Literal[
    "route_http_503",
    "workload_not_ready",
    "pod_crash_or_pull",
    "generic_fail",
    "healthy",
]


def detect_symptom_family(snapshot: InvestigationSnapshot) -> SymptomFamilyId:
    """Classify the investigation into a symptom pack.

    Container failure symptoms win over traffic/503 so crash/pull packs are
    scored with the right priors (R5). Connectivity-only failures stay on
    ``route_http_503``.
    """
    hops = {h.hop: h for h in snapshot.hops}
    failing = {h.hop for h in snapshot.hops if h.status in {"fail", "warn"}}

    if not failing and _pods_look_clean(snapshot):
        return "healthy"

    symptoms = _all_symptoms(snapshot)
    if _container_failure_symptoms(symptoms, snapshot):
        return "pod_crash_or_pull"

    traffic = hops.get("traffic")
    if traffic and traffic.status in {"fail", "warn"} and _looks_http_error(traffic.detail):
        return "route_http_503"

    if failing & {"route", "endpoints", "service", "traffic"}:
        return "route_http_503"

    wl = snapshot.workload
    if wl and wl.desired and wl.desired > 0 and wl.ready is not None and wl.ready < wl.desired:
        return "workload_not_ready"

    if failing:
        return "generic_fail"
    return "healthy"


def _container_failure_symptoms(symptoms: set[str], snapshot: InvestigationSnapshot) -> bool:
    if symptoms & {
        "CrashLoopBackOff",
        "ImagePullBackOff",
        "ErrImagePull",
        "CreateContainerConfigError",
        "OOMKilled",
    }:
        return True
    # Hop / event text fallback when symptoms not yet normalized
    blob = " ".join(
        [
            *(p.phase or "" for p in snapshot.pods),
            *(h.detail or "" for h in snapshot.hops if h.hop in {"pods", "container"}),
            *(f"{e.reason} {e.message}" for e in snapshot.events),
        ]
    ).lower()
    return any(
        tok in blob
        for tok in (
            "crashloopbackoff",
            "imagepullbackoff",
            "errimagepull",
            "createcontainerconfigerror",
            "oomkilled",
        )
    )


def _looks_http_error(detail: str | None) -> bool:
    blob = (detail or "").lower()
    return any(
        tok in blob
        for tok in (
            "503",
            "502",
            "500",
            "504",
            "http",
            "timeout",
            "refused",
            "error",
            "connection",
        )
    )


def _all_symptoms(snapshot: InvestigationSnapshot) -> set[str]:
    out: set[str] = set()
    for pod in snapshot.pods:
        out.update(pod.symptoms)
    return out


def _pods_look_clean(snapshot: InvestigationSnapshot) -> bool:
    if any(_all_symptoms(snapshot)):
        return False
    if not snapshot.pods:
        return True
    return all((p.phase or "") == "Running" and p.ready is not False for p in snapshot.pods)
