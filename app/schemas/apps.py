"""Per-app connectivity flow schemas (Route → Service → Endpoints → Pods → Nodes)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.app_resources import AppEnrichment
from app.schemas.change_context import ChangeContext

HopStatus = Literal["pass", "warn", "fail", "no_access", "unavailable", "n/a"]
AppFilter = Literal["all", "failing", "routes", "demo"]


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


class AppFlowsReport(BaseModel):
    generated_at: str
    connection_mode: str
    apps: list[AppFlowReport] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)
