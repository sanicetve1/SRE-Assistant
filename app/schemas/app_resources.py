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


class ResourceRef(BaseModel):
    """A single OCP resource the app references."""

    kind: str
    name: str
    detail: str | None = None  # e.g. "mounted at /etc/config", "Bound · 5Gi"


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


class EventEntry(BaseModel):
    """A recent event for the app (timeline)."""

    reason: str
    message: str
    type: str = "Normal"  # Normal | Warning
    involved: str | None = None
    timestamp: str | None = None
    count: int = 1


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
    pods: list[PodMetrics] = Field(default_factory=list)
    rollout: RolloutInfo | None = None
    resources: list[ResourceGroup] = Field(default_factory=list)
    nodes: list[NodeCondition] = Field(default_factory=list)
    # access state for node reads (nodes are cluster-scoped; a namespaced user
    # often cannot read them → rbac_denied)
    nodes_state: AccessState = "ok"
    events: list[EventEntry] = Field(default_factory=list)
    coverage: CoverageInfo | None = None
