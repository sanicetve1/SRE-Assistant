"""App card enrichment schemas (AE track).

These types describe the *metrics* and *OCP resource inventory* shown per app
card. Everything is additive and optional: when ``APP_CARD_ENRICHMENT`` is off
the scanner never builds these and ``AppFlowReport.enrichment`` stays ``None``.

Design rule: every field that comes from a cluster read carries an explicit
:class:`AccessState` so the UI can always say *why* a value is missing
("Access denied (RBAC)", "Not used", "Metrics unavailable") instead of showing
a silent gap. This makes the card meaningful on a fully working OCP cluster and
on a locked-down namespace alike.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# ok           → read succeeded, value present
# rbac_denied  → 401/403 (RBAC) blocked the read
# unavailable  → API unreachable / other error / client method missing
# not_used     → resource type exists in cluster but this app does not use it
# no_metrics   → metrics.k8s.io not installed / not reporting (404/503)
AccessState = Literal["ok", "rbac_denied", "unavailable", "not_used", "no_metrics"]


class QuotaMetric(BaseModel):
    """One ResourceQuota hard/used pair for progress bars in the namespace panel."""

    key: str  # e.g. "requests.cpu"
    label: str  # e.g. "CPU requests"
    used: str | None = None
    hard: str
    pct: float | None = None  # used/hard * 100; None when not computable


class LimitRangeDefaults(BaseModel):
    """Structured LimitRange defaults for the namespace panel definition list."""

    type: str = "Container"  # Container | Pod | ...
    request_cpu: str | None = None
    request_memory: str | None = None
    limit_cpu: str | None = None
    limit_memory: str | None = None
    min_cpu: str | None = None
    min_memory: str | None = None
    max_cpu: str | None = None
    max_memory: str | None = None


class ResourceRef(BaseModel):
    """A single OCP resource the app references."""

    kind: str
    name: str
    detail: str | None = None  # e.g. "mounted at /etc/config", "bound · 5Gi"
    # Namespace-panel structured fields (optional; app-card chips still use detail)
    metrics: list[QuotaMetric] = Field(default_factory=list)
    limit_defaults: list[LimitRangeDefaults] = Field(default_factory=list)


class ResourceGroup(BaseModel):
    """All resources of one kind used by the app, plus their access state."""

    kind: str  # "ConfigMap" | "Secret" | "PVC" | "HPA" | "ResourceQuota" | ...
    state: AccessState = "ok"
    items: list[ResourceRef] = Field(default_factory=list)
    note: str | None = None  # human note when state != ok (e.g. RBAC message)


class ContainerResources(BaseModel):
    """Per-container requests/limits, live usage, and restart health."""

    name: str
    cpu_request: str | None = None
    cpu_limit: str | None = None
    mem_request: str | None = None
    mem_limit: str | None = None
    # live usage (from metrics.k8s.io); None until AE3 fills it
    cpu_usage: str | None = None
    mem_usage: str | None = None
    # usage as a percent of limit (fallback: request). None when not computable.
    cpu_pct: float | None = None
    mem_pct: float | None = None
    restarts: int = 0
    last_terminated: str | None = None  # e.g. "OOMKilled (exit 137)"


class PodMetrics(BaseModel):
    """One pod: identity, health, per-container capacity, metrics access state."""

    name: str
    phase: str = "Unknown"
    ready: bool = False
    node: str | None = None
    containers: list[ContainerResources] = Field(default_factory=list)
    # whether *live usage* could be read for this pod
    metrics_state: AccessState = "ok"


class AppMetrics(BaseModel):
    """App-level aggregate capacity across the app's pods (warn-bar source)."""

    metrics_state: AccessState = "ok"
    pod_count: int = 0
    cpu_usage: str | None = None
    cpu_limit: str | None = None
    cpu_pct: float | None = None
    mem_usage: str | None = None
    mem_limit: str | None = None
    mem_pct: float | None = None


class AppQuotaShare(BaseModel):
    """This app's resource *requests* as a share of the namespace deploy quota pool.

    Denominator is typically the ``compute-deploy`` ResourceQuota (not
    ``compute-build``). This is what belongs on an app card — not the full
    namespace quota inventory.
    """

    state: AccessState = "ok"
    quota_name: str | None = None  # e.g. compute-deploy
    cpu_request: str | None = None  # this app
    cpu_quota: str | None = None  # namespace hard
    cpu_pct: float | None = None
    mem_request: str | None = None
    mem_quota: str | None = None
    mem_pct: float | None = None
    note: str | None = None


class NetworkPolicySummary(BaseModel):
    """One NetworkPolicy as it applies to this app (structure-based, not name heuristics)."""

    name: str
    scope: Literal["namespace_wide", "app"] = "app"
    affects_ingress: bool = False
    affects_egress: bool = False
    isolating_ingress: bool = False  # Ingress selected, zero allow rules
    isolating_egress: bool = False
    rule_hint: str | None = None


class TrafficPosture(BaseModel):
    """App-scoped ingress/egress posture derived from NetworkPolicy structure.

    Classification is OCP-generic:
    - empty podSelector → namespace-wide (applies to all pods in the namespace)
    - labeled podSelector matching this app → app-scoped
    Modes follow Kubernetes NP union semantics for selected pods.
    """

    state: AccessState = "ok"
    ingress_mode: Literal["open", "restricted", "isolated", "unknown"] = "unknown"
    egress_mode: Literal["open", "restricted", "isolated", "unknown"] = "unknown"
    namespace_wide_count: int = 0
    namespace_wide_summary: str | None = None
    app_policies: list[NetworkPolicySummary] = Field(default_factory=list)
    isolating: bool = False
    warning: str | None = None
    note: str | None = None


class RolloutInfo(BaseModel):
    """Workload rollout/replica status."""

    kind: str | None = None  # Deployment | StatefulSet | ...
    desired: int = 0
    ready: int = 0
    updated: int = 0
    available: int = 0
    detail: str | None = None  # e.g. "rollout in progress", "2/2 updated"


class NodeCondition(BaseModel):
    """A node hosting the app and its readiness/pressure conditions."""

    name: str
    ready: bool = True
    issues: list[str] = Field(default_factory=list)  # e.g. ["MemoryPressure"]


class NodeCapacity(BaseModel):
    """Cluster node capacity and allocatable resources (Option C1)."""

    name: str
    cpu_capacity: str | None = None
    cpu_allocatable: str | None = None
    mem_capacity: str | None = None
    mem_allocatable: str | None = None
    cpu_allocatable_cores: float | None = None
    mem_allocatable_bytes: int | None = None


class EventEntry(BaseModel):
    """A recent event for the app (timeline)."""

    reason: str
    message: str
    type: str = "Normal"  # Normal | Warning
    involved: str | None = None
    timestamp: str | None = None
    count: int = 1


class StartupTriageFinding(BaseModel):
    """Deterministic startup-failure signal with evidence and guidance."""

    code: str
    title: str
    confidence: float = 0.0
    severity: Literal["critical", "high", "medium"] = "medium"
    summary: str
    evidence: list[str] = Field(default_factory=list)
    recommendation: str | None = None


class StartupTriage(BaseModel):
    """Startup-failure triage data for failed apps."""

    state: AccessState = "ok"
    findings: list[StartupTriageFinding] = Field(default_factory=list)
    top_reason: str | None = None
    log_snippets: list[str] = Field(default_factory=list)
    note: str | None = None


class CoverageInfo(BaseModel):
    """Footer listing what the enrichment block checked vs did not check."""

    checked: list[str] = Field(default_factory=list)
    not_checked: list[str] = Field(default_factory=list)


class AppEnrichment(BaseModel):
    """Everything the enrichment track attaches to an app card.

    All sub-sections are optional so phases can fill them incrementally; the UI
    renders whatever is present and shows access states for the rest.
    """

    app_metrics: AppMetrics | None = None
    quota_share: AppQuotaShare | None = None
    traffic_posture: TrafficPosture | None = None
    pods: list[PodMetrics] = Field(default_factory=list)
    rollout: RolloutInfo | None = None
    resources: list[ResourceGroup] = Field(default_factory=list)
    nodes: list[NodeCondition] = Field(default_factory=list)
    # access state for node reads (nodes are cluster-scoped; a namespaced user
    # often cannot read them → rbac_denied)
    nodes_state: AccessState = "ok"
    events: list[EventEntry] = Field(default_factory=list)
    startup_triage: StartupTriage | None = None
    coverage: CoverageInfo | None = None
