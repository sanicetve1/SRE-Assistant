"""Hypothesis contracts — support / weaken / exclude (R1)."""

from __future__ import annotations

from dataclasses import dataclass

from app.diagnostic.reasoning.findings import FindingId
from app.diagnostic.reasoning.symptom import SymptomFamilyId
from app.diagnostic.types import CauseId, HopId


@dataclass(frozen=True)
class EvidenceClause:
    finding: FindingId
    weight: float


@dataclass(frozen=True)
class HypothesisContract:
    id: CauseId
    layer: HopId
    priors: dict[SymptomFamilyId, float]
    requires_any: tuple[FindingId, ...]
    support: tuple[EvidenceClause, ...]
    weaken: tuple[EvidenceClause, ...] = ()
    exclude: tuple[FindingId, ...] = ()


def _c(
    finding: FindingId,
    weight: float,
) -> EvidenceClause:
    return EvidenceClause(finding=finding, weight=weight)


# Contracts for causes used by route_http_503 (+ shared causes reusable later).
CONTRACTS: tuple[HypothesisContract, ...] = (
    HypothesisContract(
        id="route_missing",
        layer="route",
        priors={"route_http_503": 0.15, "generic_fail": 0.1},
        requires_any=("F_ROUTE_MISSING",),
        support=(_c("F_ROUTE_MISSING", 0.75),),
        exclude=("F_ENDPOINTS_READY_OK",),
    ),
    HypothesisContract(
        id="route_not_admitted",
        layer="route",
        priors={"route_http_503": 0.20, "generic_fail": 0.1},
        requires_any=("F_ROUTE_NOT_ADMITTED",),
        support=(_c("F_ROUTE_NOT_ADMITTED", 0.70),),
        weaken=(_c("F_ENDPOINTS_READY_ZERO", 0.10),),
        exclude=("F_ROUTE_MISSING",),
    ),
    HypothesisContract(
        id="selector_mismatch",
        layer="endpoints",
        priors={"route_http_503": 0.25, "generic_fail": 0.15, "workload_not_ready": 0.1},
        requires_any=("F_SELECTOR_MISMATCH",),
        support=(
            _c("F_SELECTOR_MISMATCH", 0.65),
            _c("F_ENDPOINTS_READY_ZERO", 0.20),
            _c("F_NO_PODS", 0.10),
        ),
        weaken=(
            _c("F_PODS_RUNNING_NOT_READY", 0.50),
            _c("F_PODS_CRASHING", 0.40),
        ),
        exclude=("F_ENDPOINTS_READY_OK", "F_SCALED_TO_ZERO"),
    ),
    HypothesisContract(
        id="port_mismatch",
        layer="service",
        priors={"route_http_503": 0.20, "generic_fail": 0.1},
        requires_any=("F_PORT_MISMATCH",),
        support=(
            _c("F_PORT_MISMATCH", 0.65),
            _c("F_TRAFFIC_HTTP_5XX", 0.20),
            _c("F_ENDPOINTS_READY_OK", 0.15),
        ),
        weaken=(_c("F_PODS_CRASHING", 0.25),),
        exclude=("F_SERVICE_MISSING",),
    ),
    HypothesisContract(
        id="scaled_to_zero",
        layer="workload",
        priors={
            "route_http_503": 0.30,
            "workload_not_ready": 0.35,
            "generic_fail": 0.2,
        },
        requires_any=("F_SCALED_TO_ZERO",),
        support=(
            _c("F_SCALED_TO_ZERO", 0.75),
            _c("F_NO_PODS", 0.15),
            _c("F_ENDPOINTS_READY_ZERO", 0.10),
        ),
    ),
    HypothesisContract(
        id="no_pods",
        layer="pods",
        priors={"route_http_503": 0.20, "workload_not_ready": 0.25, "generic_fail": 0.15},
        requires_any=("F_NO_PODS",),
        support=(
            _c("F_NO_PODS", 0.55),
            _c("F_ENDPOINTS_READY_ZERO", 0.20),
        ),
        weaken=(_c("F_SCALED_TO_ZERO", 0.55), _c("F_SELECTOR_MISMATCH", 0.30)),
        exclude=("F_PODS_RUNNING_NOT_READY", "F_PODS_CRASHING", "F_ENDPOINTS_READY_OK"),
    ),
    HypothesisContract(
        id="pod_unschedulable",
        layer="pods",
        priors={
            "route_http_503": 0.20,
            "workload_not_ready": 0.30,
            "generic_fail": 0.15,
        },
        requires_any=("F_PODS_PENDING",),
        support=(
            _c("F_PODS_PENDING", 0.60),
            _c("F_ENDPOINTS_READY_ZERO", 0.15),
            _c("F_NO_PODS", 0.10),
        ),
        weaken=(
            _c("F_QUOTA_EXCEEDED", 0.35),
            _c("F_PODS_CONFIG_ERROR", 0.55),
            _c("F_PODS_IMAGE_PULL", 0.40),
        ),
        exclude=(
            "F_SCALED_TO_ZERO",
            "F_ENDPOINTS_READY_OK",
            "F_PODS_CONFIG_ERROR",
        ),
    ),
    HypothesisContract(
        id="resource_quota_exceeded",
        layer="pods",
        priors={
            "route_http_503": 0.15,
            "workload_not_ready": 0.25,
            "generic_fail": 0.15,
        },
        requires_any=("F_QUOTA_EXCEEDED",),
        support=(
            _c("F_QUOTA_EXCEEDED", 0.70),
            _c("F_PODS_PENDING", 0.20),
        ),
        exclude=("F_SCALED_TO_ZERO",),
    ),
    HypothesisContract(
        id="image_pull",
        layer="container",
        priors={
            "route_http_503": 0.25,
            "pod_crash_or_pull": 0.42,
            "workload_not_ready": 0.25,
            "generic_fail": 0.2,
        },
        requires_any=("F_PODS_IMAGE_PULL",),
        support=(
            _c("F_PODS_IMAGE_PULL", 0.72),
            _c("F_ENDPOINTS_READY_ZERO", 0.12),
            _c("F_NO_PODS", 0.08),
            _c("F_PODS_PENDING", 0.10),
        ),
        weaken=(_c("F_PODS_CRASHING", 0.25),),
        exclude=("F_SCALED_TO_ZERO",),
    ),
    HypothesisContract(
        id="crash_loop",
        layer="container",
        priors={
            "route_http_503": 0.28,
            "pod_crash_or_pull": 0.45,
            "workload_not_ready": 0.2,
            "generic_fail": 0.25,
        },
        requires_any=("F_PODS_CRASHING",),
        support=(
            _c("F_PODS_CRASHING", 0.72),
            _c("F_ENDPOINTS_READY_ZERO", 0.12),
            _c("F_TRAFFIC_HTTP_5XX", 0.08),
        ),
        weaken=(_c("F_OOM", 0.35),),
        exclude=("F_SCALED_TO_ZERO", "F_ENDPOINTS_READY_OK"),
    ),
    HypothesisContract(
        id="oom_killed",
        layer="container",
        priors={
            "route_http_503": 0.15,
            "pod_crash_or_pull": 0.38,
            "generic_fail": 0.15,
        },
        requires_any=("F_OOM",),
        support=(
            _c("F_OOM", 0.72),
            _c("F_PODS_CRASHING", 0.15),
        ),
        exclude=("F_SCALED_TO_ZERO",),
    ),
    HypothesisContract(
        id="config_key_missing",
        layer="container",
        priors={
            "route_http_503": 0.22,
            "pod_crash_or_pull": 0.42,
            "workload_not_ready": 0.2,
            "generic_fail": 0.25,
        },
        requires_any=("F_PODS_CONFIG_ERROR",),
        support=(
            _c("F_PODS_CONFIG_ERROR", 0.75),
            _c("F_PODS_PENDING", 0.10),
        ),
        exclude=("F_SCALED_TO_ZERO",),
    ),
    HypothesisContract(
        id="readiness_failing",
        layer="container",
        priors={
            "route_http_503": 0.30,
            "workload_not_ready": 0.25,
            "generic_fail": 0.15,
            "pod_crash_or_pull": 0.05,
        },
        requires_any=(
            "F_ENDPOINTS_READY_ZERO",
            "F_ENDPOINTS_NOT_READY_ONLY",
            "F_TRAFFIC_HTTP_5XX",
            "F_PODS_RUNNING_NOT_READY",
        ),
        support=(
            _c("F_PODS_RUNNING_NOT_READY", 0.55),
            _c("F_PROBE_FAILURE_EVENTS", 0.30),
            _c("F_ENDPOINTS_NOT_READY_ONLY", 0.25),
            _c("F_ENDPOINTS_READY_ZERO", 0.15),
        ),
        weaken=(
            _c("F_SELECTOR_MISMATCH", 0.55),
            _c("F_PODS_CRASHING", 0.55),
            _c("F_PODS_IMAGE_PULL", 0.55),
            _c("F_PODS_CONFIG_ERROR", 0.50),
            _c("F_ROLLOUT_IN_PROGRESS", 0.25),
        ),
        exclude=(
            "F_NO_PODS",
            "F_SCALED_TO_ZERO",
            "F_ROUTE_NOT_ADMITTED",
            "F_ROUTE_MISSING",
            "F_PODS_CRASHING",
            "F_PODS_IMAGE_PULL",
            "F_PODS_CONFIG_ERROR",
            "F_OOM",
        ),
    ),
    HypothesisContract(
        id="traffic_http_error",
        layer="traffic",
        priors={"route_http_503": 0.15, "generic_fail": 0.1},
        requires_any=("F_TRAFFIC_HTTP_5XX",),
        support=(
            _c("F_TRAFFIC_HTTP_5XX", 0.40),
            _c("F_ENDPOINTS_READY_OK", 0.45),
        ),
        weaken=(
            _c("F_ENDPOINTS_READY_ZERO", 0.60),
            _c("F_PORT_MISMATCH", 0.30),
            _c("F_PODS_CRASHING", 0.25),
            _c("F_PODS_RUNNING_NOT_READY", 0.25),
        ),
    ),
    HypothesisContract(
        id="network_policy_blocked",
        layer="traffic",
        priors={"route_http_503": 0.10, "generic_fail": 0.1},
        requires_any=("F_NETWORK_POLICY_ISOLATED",),
        support=(
            _c("F_NETWORK_POLICY_ISOLATED", 0.50),
            _c("F_TRAFFIC_HTTP_5XX", 0.25),
            _c("F_ENDPOINTS_READY_OK", 0.20),
        ),
        weaken=(_c("F_ENDPOINTS_READY_ZERO", 0.50),),
    ),
    HypothesisContract(
        id="rollout_stuck",
        layer="workload",
        priors={"route_http_503": 0.10, "workload_not_ready": 0.30, "generic_fail": 0.1},
        requires_any=("F_ROLLOUT_STUCK",),
        support=(
            _c("F_ROLLOUT_STUCK", 0.70),
            _c("F_ROLLOUT_IN_PROGRESS", 0.15),
        ),
        exclude=("F_SCALED_TO_ZERO",),
    ),
    HypothesisContract(
        id="healthy",
        layer="route",
        priors={"healthy": 0.80},
        requires_any=(),
        support=(),
    ),
)


CONTRACT_BY_ID: dict[CauseId, HypothesisContract] = {c.id: c for c in CONTRACTS}


def contracts_for_family(family: SymptomFamilyId) -> list[HypothesisContract]:
    if family == "healthy":
        return [CONTRACT_BY_ID["healthy"]]
    out = [c for c in CONTRACTS if c.priors.get(family, 0) > 0 and c.id != "healthy"]
    return out
