"""SRE card UX — verify layout logic against sandbox flow fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.web.server import app

FLOWS_JSON = Path(__file__).resolve().parents[2] / "data" / "flows-final.json"

PLATFORM_KINDS = {
    "ResourceQuota",
    "LimitRange",
    "NetworkPolicy",
    "PDB",
    "Route",
    "SCC",
    "ServiceAccount",
}


def _split_resources(groups):
    app_res, platform = [], []
    for g in groups or []:
        (platform if g.get("kind") in PLATFORM_KINDS else app_res).append(g)
    return app_res, platform


def _is_app_specific(name: str, app_name: str) -> bool:
    return app_name in (name or "")


def filter_platform_for_app(enr, app, diagnosis):
    app_name = app["app"]
    root_cause = (diagnosis or {}).get("root_cause")
    event_blob = " ".join(
        f"{e.get('reason', '')} {e.get('message', '')}" for e in (enr or {}).get("events") or []
    ).lower()
    quota_relevant = root_cause == "resource_quota_exceeded" or "exceeded quota" in event_blob

    _, platform = _split_resources((enr or {}).get("resources"))
    out = []
    for g in platform:
        if g.get("state") == "not_used":
            continue
        if g.get("kind") in ("ResourceQuota", "LimitRange"):
            if quota_relevant:
                out.append(g)
            continue
        if g.get("kind") == "NetworkPolicy":
            items = [it for it in (g.get("items") or []) if _is_app_specific(it.get("name", ""), app_name)]
            if items:
                out.append({**g, "items": items})
            elif g.get("state") != "ok":
                out.append(g)
            continue
        if g.get("state") == "rbac_denied" or (g.get("items") or []):
            out.append(g)
    return out


def problem_hops(hops):
    return [h for h in hops or [] if h.get("status") in ("fail", "warn", "unknown")]


def _load_demo_apps():
    if not FLOWS_JSON.is_file():
        pytest.skip("flows-final.json not present (run sandbox scan locally)")
    data = json.loads(FLOWS_JSON.read_text(encoding="utf-8"))
    by_name = {a["app"]: a for a in data.get("apps") or []}
    for name in ("flow-broken", "flow-degraded", "flow-healthy"):
        if name not in by_name:
            pytest.skip(f"{name} missing from flows-final.json")
    return by_name


def test_html_sre_section_markers():
    html = TestClient(app).get("/legacy").text
    for marker in (
        "sortAppsBySeverity",
        "renderFailingCardBody",
        "renderHealthyCompactBody",
        "filterPlatformForApp",
        "CAUSE_EVIDENCE_PRIORITY",
        "hop-path-toggle",
        "why-list",
        "Show what was checked",
    ):
        assert marker in html, marker


def test_html_namespace_dashboard_markers():
    html = TestClient(app).get("/legacy").text
    for marker in (
        "initNamespaceSelector",
        "renderNamespacePlatform",
        "nsPlatformPanel",
        "nsSelector",
        "selectedNamespace",
        "Project quotas",
        "Container defaults",
        "renderNamespaceQuotas",
        "Can't read cluster node capacity",
        "Pod capacity (usage vs container limit)",
    ):
        assert marker in html, marker


def test_flow_broken_success_criteria():
    apps = _load_demo_apps()
    app = apps["flow-broken"]
    diag = app["diagnosis"]
    assert diag["root_cause"] == "config_key_missing"
    hops = problem_hops(app["hops"])
    hop_ids = {h["id"] for h in hops}
    assert "traffic" in hop_ids
    assert "pods" in hop_ids
    actions = diag.get("operator_actions") or []
    assert any("pod" in (a.get("command") or "").lower() for a in actions)
    platform = filter_platform_for_app(app.get("enrichment"), app, diag)
    np_items = [
        it["name"]
        for g in platform
        if g.get("kind") == "NetworkPolicy"
        for it in (g.get("items") or [])
    ]
    assert not any(name.startswith("allow-from-") for name in np_items)


def test_flow_degraded_no_namespace_np_wall():
    apps = _load_demo_apps()
    app = apps["flow-degraded"]
    diag = app["diagnosis"]
    assert diag.get("root_cause")
    hops = problem_hops(app["hops"])
    assert any(h["id"] == "endpoints" for h in hops)
    platform = filter_platform_for_app(app.get("enrichment"), app, diag)
    np_names = [
        it["name"]
        for g in platform
        if g.get("kind") == "NetworkPolicy"
        for it in (g.get("items") or [])
    ]
    assert "flow-degraded-isolated" in np_names
    assert not any(n.startswith("allow-from-") for n in np_names)
    quota = [g for g in platform if g.get("kind") == "ResourceQuota"]
    assert quota == []


def test_flow_healthy_compact_criteria():
    apps = _load_demo_apps()
    app = apps["flow-healthy"]
    assert app["overall_status"] == "pass"
    assert not problem_hops(app["hops"])
    diag = app["diagnosis"]
    assert diag.get("root_cause") == "healthy"
    platform = filter_platform_for_app(app.get("enrichment"), app, diag)
    assert not any(g.get("kind") == "ResourceQuota" for g in platform)
