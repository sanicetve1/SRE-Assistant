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


class EventInfo(BaseModel):
    reason: str = ""
    message: str = ""
    involved_name: str = ""
    type: str = ""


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
