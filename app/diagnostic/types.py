"""Diagnostic engine contracts (Phase D01).

Pure data types for InvestigationSnapshot → Diagnosis. No scoring or graph hooks.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = 1

HopId = Literal[
    "route",
    "traffic",
    "service",
    "endpoints",
    "workload",
    "pods",
    "container",
    "nodes",
]

# Fixed v1 order — append only; never reorder without schema bump.
HOP_ORDER: tuple[HopId, ...] = (
    "route",
    "traffic",
    "service",
    "endpoints",
    "workload",
    "pods",
    "container",
    "nodes",
)

HopObsStatus = Literal["ok", "warn", "fail", "unknown", "n/a"]

CauseId = Literal[
    "scaled_to_zero",
    "no_pods",
    "config_key_missing",
    "image_pull",
    "crash_loop",
    "readiness_failing",
    "traffic_http_error",
    "selector_mismatch",
    "healthy",
    "oom_killed",
    "volume_mount_failed",
    "pod_unschedulable",
    "route_missing",
    "route_not_admitted",
    "port_mismatch",
    # PD track — platform / medium (Tier-2); scored only when platform snapshot present
    "rollout_stuck",
    "resource_quota_exceeded",
    "network_policy_blocked",
    "pdb_blocks_disruption",
    "pvc_pending",
    "secret_key_missing",
    "route_tls_misconfigured",
    "service_account_forbidden",
    "image_pull_secret_missing",
    # IG3 — shared OpenShift ingress / router platform degradation
    "ingress_platform_degraded",
]

DiagnosisStatus = Literal[
    "complete",
    "needs_probe",
    "inconclusive",
    "skipped",
]

Severity = Literal["info", "medium", "high"]


class HopObservation(BaseModel):
    hop: HopId
    status: HopObsStatus = "unknown"
    detail: str = ""


class WorkloadInfo(BaseModel):
    kind: str | None = None  # Deployment | StatefulSet | DeploymentConfig | …
    name: str | None = None
    desired: int | None = None
    ready: int | None = None


class PodInfo(BaseModel):
    name: str
    phase: str | None = None
    ready: bool | None = None
    symptoms: list[str] = Field(default_factory=list)
    last_exit_code: int | None = None
    last_termination_reason: str | None = None


class EventInfo(BaseModel):
    reason: str = ""
    message: str = ""
    involved_name: str = ""
    type: str = ""


class PlatformRollout(BaseModel):
    """Workload rollout signals for platform diagnosis (PD0)."""

    kind: str | None = None
    desired: int = 0
    ready: int = 0
    updated: int = 0
    available: int = 0
    detail: str | None = None
    stuck: bool = False


class PlatformSnapshot(BaseModel):
    """Platform-layer signals attached to an investigation snapshot (PD0).

    Populated at scan time from enrichment or direct API reads. When absent the
    engine behaves exactly like Tier-1-only diagnosis.
    """

    rollout: PlatformRollout | None = None
    quota_exceeded: bool = False
    quota_detail: str | None = None
    network_policy_count: int = 0
    network_policy_isolated: bool = False
    pdb_present: bool = False
    pdb_detail: str | None = None
    pvc_pending: list[str] = Field(default_factory=list)
    secret_key_missing: bool = False
    route_tls_insecure: bool = False
    route_tls_detail: str | None = None
    service_account_rbac_denied: bool = False
    service_account_no_bindings: bool = False
    scheduling_headroom_low: bool = False
    image_pull_secret_missing: bool = False
    # IG1+: shared ingress / router platform (stamped from cluster collector)
    ingress_degraded: bool = False
    ingress_detail: str | None = None
    ingress_controllers_desired: int = 0
    ingress_controllers_available: int = 0
    ingress_router_pods: int = 0
    ingress_router_pods_ready: int = 0


class EvidenceFact(BaseModel):
    ref: str = ""
    fact: str


class NextProbe(BaseModel):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class OperatorAction(BaseModel):
    action: str
    command: str
    reason: str
    risk: str = "operator"


class InvestigationSnapshot(BaseModel):
    """Normalized input to the diagnostic engine (any app, any cluster)."""

    schema_version: int = SCHEMA_VERSION
    namespace: str
    app: str
    hops: list[HopObservation] = Field(default_factory=list)
    workload: WorkloadInfo | None = None
    pods: list[PodInfo] = Field(default_factory=list)
    events: list[EventInfo] = Field(default_factory=list)
    resources: dict[str, Any] = Field(default_factory=dict)
    platform: PlatformSnapshot | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    # Expected cause for golden fixtures only (ignored by live diagnose later)
    expected_root_cause: CauseId | None = None


class Diagnosis(BaseModel):
    """Engine output — LLM narrates this; suggestions bind to operator_actions."""

    schema_version: int = SCHEMA_VERSION
    app: str = ""
    namespace: str = ""
    failing_hop: HopId | None = None
    root_cause: CauseId | None = None
    confidence: float = 0.0
    summary: str = ""
    evidence: list[EvidenceFact] = Field(default_factory=list)
    ruled_out: list[CauseId] = Field(default_factory=list)
    open_hypotheses: list[CauseId] = Field(default_factory=list)
    next_probe: NextProbe | None = None
    operator_actions: list[OperatorAction] = Field(default_factory=list)
    status: DiagnosisStatus = "skipped"
    # Reasoning engine (R0+) — optional; empty when DIAGNOSTIC_REASONING=off
    symptom_family: str | None = None
    supporting_evidence: list[EvidenceFact] = Field(default_factory=list)
    contradicting_evidence: list[EvidenceFact] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    findings: list[str] = Field(default_factory=list)
    hypothesis_scores: list[dict[str, Any]] = Field(default_factory=list)
    reasoning_engine: bool = False
