"""AE — per-namespace read bundle shared across an app's enrichment build.

Namespace-scoped reads (pod metrics, config maps, secrets, PVCs, HPAs, quotas,
limit ranges, nodes) are fetched **once per namespace** here and reused for every
app in that namespace, instead of re-reading per app. Each read is guarded so a
denied/unreachable API becomes an access state rather than an exception.

AE2 needs no extra reads, so the context starts empty; later phases populate it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.scanner.enrichment.access import guarded_call
from app.schemas.app_resources import AccessState


@dataclass
class EnrichmentContext:
    namespace: str = ""

    # AE3 — live pod usage from metrics.k8s.io: pod name -> usage item
    pod_metrics: dict[str, dict] = field(default_factory=dict)
    pod_metrics_state: AccessState = "no_metrics"
    pod_metrics_note: str | None = None

    # AE4 — namespace resource lists + access state (populated later)
    reads: dict[str, tuple[AccessState, Any, str | None]] = field(default_factory=dict)


def _pod_metrics_name(item: dict) -> str:
    return (item.get("metadata", {}) or {}).get("name", "") or ""


def build_context(client: Any, namespace: str) -> EnrichmentContext:
    """Fetch the per-namespace reads used by enrichment (best-effort).

    AE3: reads live pod usage from metrics.k8s.io. A non-RBAC failure (missing
    metrics API / metrics-server down) maps to ``no_metrics`` rather than an
    error, so the card shows "Metrics unavailable" instead of breaking.
    """
    ctx = EnrichmentContext(namespace=namespace)

    state, data, note = guarded_call(
        getattr(client, "list_pod_metrics", None), namespace
    )
    if state == "ok":
        ctx.pod_metrics = {
            _pod_metrics_name(item): item for item in (data or []) if _pod_metrics_name(item)
        }
        ctx.pod_metrics_state = "ok"
    elif state == "rbac_denied":
        ctx.pod_metrics_state = "rbac_denied"
        ctx.pod_metrics_note = note
    else:
        # unavailable / missing method → metrics simply not available
        ctx.pod_metrics_state = "no_metrics"
        ctx.pod_metrics_note = note

    # AE4 — namespace resource lists (guarded; reused across all apps in the ns)
    ctx.reads["ConfigMap"] = guarded_call(
        getattr(client, "list_config_maps", None), namespace
    )
    ctx.reads["Secret"] = guarded_call(
        getattr(client, "list_secrets", None), namespace
    )
    ctx.reads["PVC"] = guarded_call(
        getattr(client, "list_persistent_volume_claims", None), namespace
    )
    ctx.reads["HPA"] = guarded_call(
        getattr(client, "list_horizontal_pod_autoscalers", None), namespace
    )

    # AE5 — namespace guards + nodes (nodes are cluster-scoped: no namespace arg)
    ctx.reads["ResourceQuota"] = guarded_call(
        getattr(client, "list_resource_quotas", None), namespace
    )
    ctx.reads["LimitRange"] = guarded_call(
        getattr(client, "list_limit_ranges", None), namespace
    )
    ctx.reads["NetworkPolicy"] = guarded_call(
        getattr(client, "list_network_policies", None), namespace
    )
    ctx.reads["PDB"] = guarded_call(
        getattr(client, "list_pod_disruption_budgets", None), namespace
    )
    ctx.reads["RoleBinding"] = guarded_call(
        getattr(client, "list_role_bindings", None), namespace
    )
    ctx.reads["_nodes"] = guarded_call(getattr(client, "list_nodes", None))

    return ctx
