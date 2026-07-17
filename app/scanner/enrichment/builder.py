"""AE — assemble :class:`AppEnrichment` for one app.

This is the single entry point the scanner calls (behind the flag). Each phase
fills more of the enrichment; unfilled sections stay empty/None and the UI shows
their access state. Everything here is best-effort and must not raise.
"""

from __future__ import annotations

from typing import Any

from app.schemas.app_resources import AppEnrichment
from app.scanner.enrichment.coverage import build_coverage
from app.scanner.enrichment.namespace_guards import build_events, build_node_conditions
from app.scanner.enrichment.platform_resources import build_platform_resource_groups
from app.scanner.enrichment.pod_basics import build_pod_metrics
from app.scanner.enrichment.resources import build_resource_groups
from app.scanner.enrichment.rollout import build_rollout
from app.scanner.enrichment.usage import build_app_metrics, merge_usage


def build_enrichment(
    *,
    app_name: str = "",
    matched_pods: list[dict],
    workload_kind: str | None,
    workload: dict | None,
    app_events: list[dict] | None = None,
    route: dict | None = None,
    ctx: Any = None,
) -> AppEnrichment:
    """Build the enrichment payload for a single app."""
    pods = [build_pod_metrics(pod) for pod in (matched_pods or [])]
    rollout = build_rollout(workload_kind, workload)

    app_metrics = None
    resources: list = []
    nodes: list = []
    nodes_state = "ok"
    events: list = []
    coverage = None
    if ctx is not None:
        merge_usage(pods, ctx)
        app_metrics = build_app_metrics(pods, ctx)
        resources = build_resource_groups(
            matched_pods=matched_pods or [],
            workload_kind=workload_kind,
            app_name=app_name,
            ctx=ctx,
        )
        resources.extend(
            build_platform_resource_groups(
                matched_pods=matched_pods or [],
                workload_kind=workload_kind,
                app_name=app_name,
                route=route,
                ctx=ctx,
            )
        )
        reads = getattr(ctx, "reads", {}) or {}
        nodes, nodes_state = build_node_conditions(matched_pods or [], reads.get("_nodes"))
        events = build_events(app_events)
        coverage = build_coverage(has_route=route is not None, has_pods=bool(matched_pods))

    return AppEnrichment(
        app_metrics=app_metrics,
        pods=pods,
        rollout=rollout,
        resources=resources,
        nodes=nodes,
        nodes_state=nodes_state,  # type: ignore[arg-type]
        events=events,
        coverage=coverage,
    )
