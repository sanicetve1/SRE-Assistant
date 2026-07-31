"""App flow scanner and /api/apps/flows dashboard API."""

import pytest
from fastapi.testclient import TestClient

from app.scanner.app_flows import AppFlowScanner
from app.web.server import app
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


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.CONNECTION_MODE", "external")
    monkeypatch.setattr("app.config.DASHBOARD_PROBE_ROUTES", False)


def _hop_by_id(report, hop_id: str):
    return next(h for h in report.hops if h.id == hop_id)


def test_flow_healthy_all_hops_pass(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS,
        deployments=[
            {
                "metadata": {"name": "flow-healthy", "namespace": NS},
                "spec": {"replicas": 2},
                "status": {"readyReplicas": 2},
            }
        ],
    )
    report = AppFlowScanner(client).run()
    app_report = next(a for a in report.apps if a.app == "flow-healthy")

    assert app_report.overall_status == "pass"
    assert _hop_by_id(app_report, "route").status == "pass"
    assert _hop_by_id(app_report, "service").status == "pass"
    assert _hop_by_id(app_report, "endpoints").detail == "2/2 ready"
    assert _hop_by_id(app_report, "pods").status == "pass"
    assert app_report.workload_kind == "Deployment"
    assert app_report.investigate_prompt is None


def test_flow_broken_highlights_endpoints_and_pods(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        endpoints=[],
        pods=FLOW_BROKEN_PODS,
        deployments=[
            {
                "metadata": {"name": "flow-broken", "namespace": NS},
                "spec": {"replicas": 2},
                "status": {"readyReplicas": 0},
            }
        ],
    )
    report = AppFlowScanner(client).run()
    app_report = next(a for a in report.apps if a.app == "flow-broken")

    assert app_report.overall_status == "fail"
    assert _hop_by_id(app_report, "route").status == "pass"
    assert _hop_by_id(app_report, "service").status == "pass"
    assert _hop_by_id(app_report, "endpoints").status == "fail"
    assert "0" in _hop_by_id(app_report, "endpoints").detail
    assert _hop_by_id(app_report, "pods").status == "fail"
    assert "CreateContainerConfigError" in _hop_by_id(app_report, "pods").detail
    assert app_report.investigate_prompt is not None
    assert "flow-broken" in app_report.investigate_prompt
    assert "Investigate ONLY app" in app_report.investigate_prompt
    assert "app=flow-broken" in app_report.investigate_prompt
    assert "Do NOT use other apps" in app_report.investigate_prompt
    assert "CreateContainerConfigError" in app_report.investigate_prompt or "Pods=" in app_report.investigate_prompt


def test_failing_apps_sorted_first(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE, FLOW_BROKEN_ROUTE],
        services=[FLOW_HEALTHY_SERVICE, FLOW_BROKEN_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS + FLOW_BROKEN_PODS,
    )
    report = AppFlowScanner(client).run()
    names = [a.app for a in report.apps]
    assert names.index("flow-broken") < names.index("flow-healthy")
    assert report.summary.get("fail", 0) >= 1
    assert report.summary.get("pass", 0) >= 1


def test_apps_flows_api_returns_report(monkeypatch, ocp_env):
    monkeypatch.setattr(
        "app.web.server.AppFlowScanner",
        lambda: AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_BROKEN_ROUTE],
                services=[FLOW_BROKEN_SERVICE],
                pods=FLOW_BROKEN_PODS,
            )
        ),
    )
    res = TestClient(app).get("/api/apps/flows")
    assert res.status_code == 200
    body = res.json()
    assert any(a["app"] == "flow-broken" for a in body["apps"])
    broken = next(a for a in body["apps"] if a["app"] == "flow-broken")
    endpoints = next(h for h in broken["hops"] if h["id"] == "endpoints")
    assert endpoints["status"] == "fail"


def test_health_scope_cluster_excludes_namespace_checks(ocp_env):
    from app.scanner.health import HealthScanner

    report = HealthScanner(FakeClusterClient()).run(scope="cluster")
    ids = {c.id for c in report.checks}
    assert "cluster_operators" in ids
    assert "nodes" in ids
    assert not any(id.endswith(":pods") for id in ids)
