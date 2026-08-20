"""Project full app-flow reports into lightweight summary list items (E0)."""

from __future__ import annotations

from typing import Any

from app.schemas.apps import AppFlowsSummaryReport, AppListItem


def top_reason_and_failing_hop(app: dict[str, Any]) -> tuple[str | None, str | None]:
    """Prefer diagnosis; fall back to hops / startup triage."""
    diag = app.get("diagnosis") or {}
    root = diag.get("root_cause")
    if root and root != "healthy":
        return str(root), diag.get("failing_hop")

    for hop in app.get("hops") or []:
        if not isinstance(hop, dict):
            continue
        if hop.get("status") in {"fail", "warn"}:
            reason = hop.get("detail") or hop.get("label")
            return (str(reason) if reason else None), hop.get("id")

    triage = ((app.get("enrichment") or {}).get("startup_triage") or {})
    top = triage.get("top_reason")
    return (str(top) if top else None), None


def project_app_list_item(app: dict[str, Any]) -> dict[str, Any]:
    """Strip heavy fields; keep list/table columns only."""
    top_reason, failing_hop = top_reason_and_failing_hop(app)
    agentic = app.get("agentic_diag") or {}
    job_status = agentic.get("status") if isinstance(agentic, dict) else None
    status = app.get("overall_status") or "n/a"
    if status not in {"pass", "warn", "degraded", "fail", "no_access", "unavailable", "n/a"}:
        status = "n/a"
    recent = False
    cc = app.get("change_context") or {}
    if isinstance(cc, dict):
        recent = bool(cc.get("recent_change"))
    quota_cpu = None
    quota_mem = None
    enr = app.get("enrichment") or {}
    if isinstance(enr, dict):
        share = enr.get("quota_share") or {}
        if isinstance(share, dict):
            quota_cpu = share.get("cpu_pct")
            quota_mem = share.get("mem_pct")
    item = AppListItem(
        app=str(app.get("app") or ""),
        namespace=str(app.get("namespace") or ""),
        workload_kind=app.get("workload_kind"),
        has_route=bool(app.get("has_route")),
        is_demo=bool(app.get("is_demo")),
        overall_status=status,
        failing_hop=failing_hop,
        top_reason=top_reason,
        http_degraded=bool(app.get("http_degraded")),
        agentic_job_status=job_status,
        recent_change=recent,
        quota_cpu_pct=quota_cpu,
        quota_mem_pct=quota_mem,
        rca_pending_count=int(app.get("rca_pending_count") or 0),
        rca_latest_reason=app.get("rca_latest_reason"),
        rca_latest_at=app.get("rca_latest_at"),
    )
    return item.model_dump()


def project_summary_report(report: dict[str, Any]) -> dict[str, Any]:
    """Build an AppFlowsSummaryReport dict from a full flows report dict."""
    apps = [
        project_app_list_item(a)
        for a in (report.get("apps") or [])
        if isinstance(a, dict)
    ]
    summary = AppFlowsSummaryReport(
        generated_at=str(report.get("generated_at") or ""),
        connection_mode=str(report.get("connection_mode") or ""),
        apps=apps,
        summary=dict(report.get("summary") or {}),
        namespace_platform=report.get("namespace_platform") or [],
        cluster_capacity=report.get("cluster_capacity"),
        namespace_banners=report.get("namespace_banners") or [],
        ingress_platform=report.get("ingress_platform"),
    )
    out = summary.model_dump()
    if "_cache" in report:
        out["_cache"] = report["_cache"]
    return out
