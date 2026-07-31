"""Phase E0 — summary API + detail endpoint (TC-E0-*)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.scanner import app_flows_cache as cache
from app.scanner.app_flows import AppFlowScanner
from app.scanner.app_flows_summary import project_app_list_item, project_summary_report
from app.web import server as srv
from tests.phase12.fake_cluster import (
    FLOW_BROKEN_PODS,
    FLOW_BROKEN_ROUTE,
    FLOW_BROKEN_SERVICE,
    FLOW_HEALTHY_ENDPOINTS,
    FLOW_HEALTHY_PODS,
    FLOW_HEALTHY_ROUTE,
    FLOW_HEALTHY_SERVICE,
    FakeClusterClient,
    NS,
)


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.CONNECTION_MODE", "external")
    monkeypatch.setattr("app.config.DASHBOARD_PROBE_ROUTES", False)
    monkeypatch.setattr("app.config.DASHBOARD_SCAN_INTERVAL_SEC", 60)
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)
    monkeypatch.setattr("app.config.DASHBOARD_DIAGNOSIS", True)


def _multi_app_client():
    return FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE, FLOW_BROKEN_ROUTE],
        services=[FLOW_HEALTHY_SERVICE, FLOW_BROKEN_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS + FLOW_BROKEN_PODS,
        deployments=[
            {
                "metadata": {"name": "flow-healthy", "namespace": NS},
                "spec": {"replicas": 2},
                "status": {"readyReplicas": 2},
            },
            {
                "metadata": {"name": "flow-broken", "namespace": NS},
                "spec": {"replicas": 2},
                "status": {"readyReplicas": 0},
            },
        ],
    )


def _factory():
    return AppFlowScanner(_multi_app_client())


def test_project_strips_heavy_fields():
    raw = {
        "app": "x",
        "namespace": "ns",
        "workload_kind": "Deployment",
        "has_route": True,
        "is_demo": False,
        "overall_status": "fail",
        "http_degraded": False,
        "hops": [{"id": "pods", "status": "fail", "detail": "0 ready", "label": "Pods"}],
        "diagnosis": {"root_cause": "crash_loop", "failing_hop": "pods"},
        "enrichment": {"startup_triage": {"top_reason": "Crash"}},
        "investigate_seed": {"a": 1},
        "agentic_diag": {"status": "running", "findings": [{"title": "x"}]},
    }
    item = project_app_list_item(raw)
    assert item["top_reason"] == "crash_loop"
    assert item["failing_hop"] == "pods"
    assert item["agentic_job_status"] == "running"
    assert "hops" not in item
    assert "enrichment" not in item
    assert "diagnosis" not in item
    assert "investigate_seed" not in item


def test_summary_view_lacks_heavy_fields(ocp_env, monkeypatch):  # TC-E0-01
    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    client = TestClient(srv.app)
    res = client.get(f"/api/apps/flows?namespace={NS}&filter=all&view=summary")
    assert res.status_code == 200
    body = res.json()
    assert body["apps"]
    for app in body["apps"]:
        assert "hops" not in app
        assert "enrichment" not in app
        assert "diagnosis" not in app
        assert "investigate_seed" not in app
        assert "overall_status" in app
        assert "app" in app


def test_full_view_unchanged(ocp_env, monkeypatch):  # TC-E0-02
    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    client = TestClient(srv.app)
    res = client.get(f"/api/apps/flows?namespace={NS}&filter=all")
    assert res.status_code == 200
    body = res.json()
    app0 = body["apps"][0]
    assert "hops" in app0
    assert "overall_status" in app0


def test_summary_payload_smaller_than_full(ocp_env, monkeypatch):  # TC-E0-03
    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    client = TestClient(srv.app)
    full = client.get(f"/api/apps/flows?namespace={NS}&filter=all&view=full").json()
    summary = client.get(f"/api/apps/flows?namespace={NS}&filter=all&view=summary").json()
    full_size = len(json.dumps(full, default=str))
    summary_size = len(json.dumps(summary, default=str))
    assert summary_size < full_size
    assert len(summary["apps"]) == len(full["apps"])


def test_detail_endpoint_from_cache(ocp_env, monkeypatch):  # TC-E0-04
    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    client = TestClient(srv.app)
    baseline = client.get(f"/api/apps/flows?namespace={NS}&filter=all&view=full")
    assert baseline.status_code == 200
    detail = client.get(f"/api/apps/flows/app?namespace={NS}&filter=all&app=flow-broken")
    assert detail.status_code == 200
    body = detail.json()
    assert body["app"] == "flow-broken"
    assert "hops" in body
    assert isinstance(body["hops"], list)


def test_project_summary_report_preserves_cache_meta():
    report = {
        "generated_at": "t",
        "connection_mode": "external",
        "apps": [
            {
                "app": "a",
                "namespace": "ns",
                "overall_status": "pass",
                "hops": [],
            }
        ],
        "summary": {"pass": 1},
        "namespace_platform": [],
        "cluster_capacity": None,
        "_cache": {"cache_hit": True},
    }
    out = project_summary_report(report)
    assert out["_cache"]["cache_hit"] is True
    assert out["apps"][0]["app"] == "a"
    assert "hops" not in out["apps"][0]
