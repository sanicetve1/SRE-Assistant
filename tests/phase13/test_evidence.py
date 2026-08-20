"""Phase 13 — dashboard evidence layer tests (TC-138–TC-145)."""

import pytest
from fastapi.testclient import TestClient

from app.scanner.app_flows import AppFlowScanner
from app.web.server import app
from tests.phase12.fake_cluster import (
    FLOW_BROKEN_EVENT,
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


def _hop(report, hop_id: str):
    return next(h for h in report.hops if h.id == hop_id)


def test_pod_hop_evidence_includes_failure_details(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        pods=FLOW_BROKEN_PODS,
        events=[FLOW_BROKEN_EVENT],
    )
    report = AppFlowScanner(client).run()
    app_report = next(a for a in report.apps if a.app == "flow-broken")
    pods_hop = _hop(app_report, "pods")

    assert pods_hop.evidence
    labels = {item.label for item in pods_hop.evidence}
    assert "flow-broken-1" in labels
    values = " ".join(item.value for item in pods_hop.evidence)
    assert "CreateContainerConfigError" in values


def test_pass_route_and_service_include_checklist(ocp_env):
    """Pass hops attach Host/TLS/Target and Selector/Ports evidence."""
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS,
    )
    report = AppFlowScanner(client).run()
    app_report = next(a for a in report.apps if a.app == "flow-healthy")

    route_hop = _hop(app_report, "route")
    assert route_hop.status == "pass"
    route_labels = {item.label for item in route_hop.evidence}
    assert {"Host", "Admitted", "TLS", "Target"} <= route_labels
    assert route_hop.commands == []  # remediation only on fail/warn

    service_hop = _hop(app_report, "service")
    assert service_hop.status == "pass"
    svc_labels = {item.label for item in service_hop.evidence}
    assert {"Type", "Ports", "Selector"} <= svc_labels
    assert service_hop.commands == []

    endpoints_hop = _hop(app_report, "endpoints")
    assert endpoints_hop.status == "pass"
    assert endpoints_hop.evidence


def test_failing_app_pass_hops_still_have_evidence(ocp_env):
    """On a broken app, Route/Service pass hops still expose checklist facts."""
    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        pods=FLOW_BROKEN_PODS,
        events=[FLOW_BROKEN_EVENT],
    )
    report = AppFlowScanner(client).run()
    app_report = next(a for a in report.apps if a.app == "flow-broken")
    route_hop = _hop(app_report, "route")
    assert route_hop.status == "pass"
    assert any(i.label == "Host" for i in route_hop.evidence)
    assert any(i.label == "Target" for i in route_hop.evidence)
    service_hop = _hop(app_report, "service")
    assert service_hop.status == "pass"
    assert any(i.label == "Selector" for i in service_hop.evidence)


def test_event_evidence_on_failing_hop(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        pods=FLOW_BROKEN_PODS,
        events=[FLOW_BROKEN_EVENT],
    )
    report = AppFlowScanner(client).run()
    app_report = next(a for a in report.apps if a.app == "flow-broken")
    pods_hop = _hop(app_report, "pods")
    event_text = " ".join(item.value for item in pods_hop.evidence)
    assert "DATABASE_URL" in event_text or "Event" in " ".join(item.label for item in pods_hop.evidence)


def test_hop_commands_for_failing_pod(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        pods=FLOW_BROKEN_PODS,
        events=[FLOW_BROKEN_EVENT],
    )
    report = AppFlowScanner(client).run()
    app_report = next(a for a in report.apps if a.app == "flow-broken")
    pods_hop = _hop(app_report, "pods")
    commands = " ".join(cmd.command for cmd in pods_hop.commands)
    assert "oc describe pod -n sanicetve1-dev flow-broken-1" in commands


def test_rule_based_insight_for_config_error(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        pods=FLOW_BROKEN_PODS,
        events=[FLOW_BROKEN_EVENT],
    )
    report = AppFlowScanner(client).run()
    app_report = next(a for a in report.apps if a.app == "flow-broken")
    assert app_report.insight
    assert "DATABASE_URL" in app_report.insight or "ConfigMap" in app_report.insight


def test_filter_failing_excludes_healthy(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE, FLOW_BROKEN_ROUTE],
        services=[FLOW_HEALTHY_SERVICE, FLOW_BROKEN_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS + FLOW_BROKEN_PODS,
        events=[FLOW_BROKEN_EVENT],
    )
    report = AppFlowScanner(client).run(app_filter="failing")
    names = {a.app for a in report.apps}
    assert "flow-broken" in names
    assert "flow-healthy" not in names


def test_filter_routes_excludes_internal_service(ocp_env):
    internal_svc = {
        "metadata": {"name": "modelmesh-serving", "namespace": NS},
        "spec": {"selector": {"app": "modelmesh"}, "ports": [{"port": 8033}]},
    }
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE, internal_svc],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS,
    )
    report = AppFlowScanner(client).run(app_filter="routes")
    names = {a.app for a in report.apps}
    assert "flow-healthy" in names
    assert "modelmesh-serving" not in names


def test_filter_demo_uses_labels(ocp_env):
    other_route = {
        "metadata": {"name": "payment-api", "namespace": NS},
        "spec": {"host": "pay.example.com", "to": {"kind": "Service", "name": "payment-api"}},
        "status": {"ingress": [{"conditions": [{"type": "Admitted", "status": "True"}]}]},
    }
    other_svc = {
        "metadata": {"name": "payment-api", "namespace": NS},
        "spec": {"selector": {"app": "pay"}, "ports": [{"port": 8080}]},
    }
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE, other_route],
        services=[FLOW_HEALTHY_SERVICE, other_svc],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS,
    )
    report = AppFlowScanner(client).run(app_filter="demo")
    names = {a.app for a in report.apps}
    assert "flow-healthy" in names
    assert "payment-api" not in names
    assert report.apps[0].is_demo is True


def test_apps_flows_api_filter_failing(monkeypatch, ocp_env):
    monkeypatch.setattr(
        "app.web.server.AppFlowScanner",
        lambda: AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_HEALTHY_ROUTE, FLOW_BROKEN_ROUTE],
                services=[FLOW_HEALTHY_SERVICE, FLOW_BROKEN_SERVICE],
                endpoints=[FLOW_HEALTHY_ENDPOINTS],
                pods=FLOW_HEALTHY_PODS + FLOW_BROKEN_PODS,
                events=[FLOW_BROKEN_EVENT],
            )
        ),
    )
    res = TestClient(app).get("/api/apps/flows?filter=failing")
    assert res.status_code == 200
    apps = res.json()["apps"]
    assert all(a["overall_status"] in {"fail", "warn"} for a in apps)
    assert any(a["app"] == "flow-broken" for a in apps)


def test_events_denied_still_discovers_apps(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE, FLOW_BROKEN_ROUTE],
        services=[FLOW_HEALTHY_SERVICE, FLOW_BROKEN_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS + FLOW_BROKEN_PODS,
        deny_events=True,
    )
    report = AppFlowScanner(client).run()
    names = {a.app for a in report.apps}
    assert "flow-healthy" in names
    assert "flow-broken" in names
    assert f"{NS}:namespace" not in names
