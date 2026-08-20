"""Per-app connectivity flow schemas (Route → Service → Endpoints → Pods → Nodes)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.agentic_diag import AgenticDiagResult
from app.schemas.app_resources import AccessState, AppEnrichment, ResourceGroup
from app.schemas.change_context import ChangeContext

HopStatus = Literal["pass", "warn", "degraded", "fail", "no_access", "unavailable", "n/a"]
AppFilter = Literal["all", "failing", "routes", "demo"]
AppFlowsView = Literal["full", "summary"]


class FlowEvidenceItem(BaseModel):
    label: str
    value: str


class FlowCommand(BaseModel):
    action: str
    command: str
    reason: str
    risk: str = "read-only"


class AppFlowHop(BaseModel):
    id: str
    label: str
    status: HopStatus
    detail: str
    evidence: list[FlowEvidenceItem] = Field(default_factory=list)
    commands: list[FlowCommand] = Field(default_factory=list)


class AppFlowReport(BaseModel):
    app: str
    namespace: str
    workload_kind: str | None = None
    route_host: str | None = None
    has_route: bool = False
    is_demo: bool = False
    insight: str | None = None
    change_context: ChangeContext | None = None
    http_degraded: bool = False
    overall_status: HopStatus
    hops: list[AppFlowHop] = Field(default_factory=list)
    investigate_prompt: str | None = None
    # D06: optional structured seed for diagnostic engine (UI may send with chat)
    investigate_seed: dict | None = None
    # DD1: deterministic diagnosis computed at scan time (present only when
    # DASHBOARD_DIAGNOSIS is enabled). Shape = Diagnosis.model_dump().
    diagnosis: dict | None = None
    # AE1: pod/app metrics + OCP resource inventory (present only when
    # APP_CARD_ENRICHMENT is enabled). Off = None = report unchanged.
    enrichment: AppEnrichment | None = None
    # AD0+: optional background deep diagnosis for failed apps.
    agentic_diag: AgenticDiagResult | None = None
    # RCA: recent kube-driven restarts/replacements (survives green hops).
    rca_pending_count: int = 0
    rca_latest_reason: str | None = None
    rca_latest_at: str | None = None
    rca_latest_old_pod: str | None = None
    rca_latest_new_pod: str | None = None


class NamespaceCapacity(BaseModel):
    """Scheduling headroom: pod requests vs node allocatable (Option C2)."""

    node_count: int = 0
    allocatable_cpu_cores: float | None = None
    allocatable_mem_bytes: int | None = None
    requested_cpu_cores: float | None = None
    requested_mem_bytes: int | None = None
    cpu_headroom_pct: float | None = None
    mem_headroom_pct: float | None = None
    unschedulable_pods: int = 0
    state: AccessState = "ok"


class NamespacePlatformSummary(BaseModel):
    """Namespace-level platform context (quota, limits, shared guards)."""

    namespace: str
    pod_count: int = 0
    network_policy_count: int = 0
    resource_quotas: ResourceGroup | None = None
    limit_ranges: ResourceGroup | None = None
    capacity: NamespaceCapacity | None = None


class NamespaceRootCauseBanner(BaseModel):
    """E4 — top-of-dashboard banner when namespace pressure drives failures."""

    namespace: str
    severity: str = "medium"
    title: str
    detail: str
    affected_apps: int = 0
    affected_app_names: list[str] = Field(default_factory=list)


class IngressPlatformSummary(BaseModel):
    """IG1 — shared ingress / router correlation snapshot (not an inventory)."""

    status: Literal["healthy", "degraded", "unknown", "unavailable"] = "unknown"
    controllers: int = 0
    controllers_available: int = 0
    router_pods: int = 0
    router_pods_ready: int = 0
    admitted_routes: int = 0
    rejected_routes: int = 0
    operator_degraded: bool = False
    operator_progressing: bool = False
    operator_detail: str | None = None
    evidence: list[str] = Field(default_factory=list)
    likely_cause: str | None = None
    recommended_actions: list[str] = Field(default_factory=list)
    affected_apps: int = 0
    affected_namespaces: int = 0
    affected_routes: int = 0
    access_state: AccessState = "ok"
    detail: str | None = None


class AppFlowsReport(BaseModel):
    generated_at: str
    connection_mode: str
    apps: list[AppFlowReport] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)
    namespace_platform: list[NamespacePlatformSummary] = Field(default_factory=list)
    cluster_capacity: NamespaceCapacity | None = None
    namespace_banners: list[NamespaceRootCauseBanner] = Field(default_factory=list)
    ingress_platform: IngressPlatformSummary | None = None


class AppListItem(BaseModel):
    """Lightweight per-app row for dense list / compact table (E0)."""

    app: str
    namespace: str
    workload_kind: str | None = None
    has_route: bool = False
    is_demo: bool = False
    overall_status: HopStatus
    failing_hop: str | None = None
    top_reason: str | None = None
    http_degraded: bool = False
    agentic_job_status: str | None = None
    recent_change: bool = False
    quota_cpu_pct: float | None = None
    quota_mem_pct: float | None = None
    rca_pending_count: int = 0
    rca_latest_reason: str | None = None
    rca_latest_at: str | None = None


class AppFlowsSummaryReport(BaseModel):
    """Summary envelope: same meta as full report, lightweight app rows."""

    generated_at: str
    connection_mode: str
    apps: list[AppListItem] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)
    namespace_platform: list[NamespacePlatformSummary] = Field(default_factory=list)
    cluster_capacity: NamespaceCapacity | None = None
    namespace_banners: list[NamespaceRootCauseBanner] = Field(default_factory=list)
    ingress_platform: IngressPlatformSummary | None = None
