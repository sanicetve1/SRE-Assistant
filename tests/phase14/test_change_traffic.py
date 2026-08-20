"""Phase 14 — change context and route traffic probe tests (TC-146–TC-150)."""

from datetime import datetime, timedelta, timezone

import pytest

from app.scanner.app_flows import AppFlowScanner
from app.scanner.route_probe import MockRouteProber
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

FLOW_DEGRADED_HOST = "flow-degraded.apps.example.com"

FLOW_DEGRADED_ROUTE = {
    "metadata": {
        "name": "flow-degraded",
        "namespace": NS,
        "labels": {"demo.ocp-agent.io/scenario": "degraded"},
    },
    "spec": {"host": FLOW_DEGRADED_HOST, "to": {"kind": "Service", "name": "flow-degraded"}},
    "status": {"ingress": [{"conditions": [{"type": "Admitted", "status": "True"}]}]},
}

FLOW_DEGRADED_SERVICE = {
    "metadata": {"name": "flow-degraded", "namespace": NS},
    "spec": {"selector": {"app": "flow-degraded"}, "ports": [{"port": 8080}]},
}

FLOW_DEGRADED_PODS = [
    {
        "metadata": {"name": "flow-degraded-0", "namespace": NS, "labels": {"app": "flow-degraded"}},
        "spec": {"node_name": "node-1"},
        "status": {
            "phase": "Running",
            "conditions": [{"type": "Ready", "status": "True"}],
            "containerStatuses": [{"name": "app", "ready": True, "state": {"running": {}}}],
        },
    },
    {
        "metadata": {"name": "flow-degraded-1", "namespace": NS, "labels": {"app": "flow-degraded"}},
        "spec": {"node_name": "node-2"},
        "status": {
            "phase": "Running",
            "conditions": [{"type": "Ready", "status": "True"}],
            "containerStatuses": [{"name": "app", "ready": True, "state": {"running": {}}}],
        },
    },
]

FLOW_DEGRADED_ENDPOINTS = {
    "metadata": {"name": "flow-degraded", "namespace": NS},
    "subsets": [{"addresses": [{"ip": "10.0.0.3"}, {"ip": "10.0.0.4"}], "notReadyAddresses": []}],
}


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.CONNECTION_MODE", "external")


def _hop(report, hop_id: str):
    return next(h for h in report.hops if h.id == hop_id)


def test_change_context_includes_workload_metadata(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        pods=FLOW_BROKEN_PODS,
        deployments=[
            {
                "metadata": {
                    "name": "flow-broken",
                    "namespace": NS,
                    "annotations": {"kubernetes.io/change-cause": "demo deploy v2"},
                },
                "spec": {
                    "replicas": 2,
                    "template": {
                        "spec": {
                            "containers": [
                                {"name": "app", "image": "registry.redhat.io/ubi9/ubi-minimal:latest"}
                            ]
                        }
                    },
                },
                "status": {"readyReplicas": 0, "observedGeneration": 3},
            }
        ],
    )
    report = AppFlowScanner(client).run()
    app = next(a for a in report.apps if a.app == "flow-broken")
    assert app.change_context is not None
    assert app.change_context.replicas_desired == 2
    assert app.change_context.replicas_ready == 0
    assert app.change_context.change_cause == "demo deploy v2"
    assert "ubi-minimal" in (app.change_context.image or "")


def test_route_probe_detects_http_500_on_degraded(ocp_env):
    prober = MockRouteProber({FLOW_DEGRADED_HOST: [200, 500, 200, 500, 200]})
    client = FakeClusterClient(
        routes=[FLOW_DEGRADED_ROUTE],
        services=[FLOW_DEGRADED_SERVICE],
        endpoints=[FLOW_DEGRADED_ENDPOINTS],
        pods=FLOW_DEGRADED_PODS,
    )
    report = AppFlowScanner(client, route_prober=prober).run(probe_routes=True)
    app = next(a for a in report.apps if a.app == "flow-degraded")
    traffic = _hop(app, "traffic")
    assert traffic.status == "warn"
    assert "HTTP 500" in traffic.detail
    assert app.http_degraded is True
    assert _hop(app, "pods").status == "pass"


def test_route_probe_pass_on_healthy(ocp_env):
    host = FLOW_HEALTHY_ROUTE["spec"]["host"]
    prober = MockRouteProber({host: [200, 200, 200]})
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS,
    )
    report = AppFlowScanner(client, route_prober=prober).run(probe_routes=True)
    app = next(a for a in report.apps if a.app == "flow-healthy")
    assert _hop(app, "traffic").status == "pass"
    assert app.http_degraded is False


def test_route_probe_timeout_graceful(ocp_env):
    host = FLOW_HEALTHY_ROUTE["spec"]["host"]
    prober = MockRouteProber({host: [-1, -1, -1]})
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        pods=FLOW_HEALTHY_PODS,
    )
    report = AppFlowScanner(client, route_prober=prober).run(probe_routes=True)
    app = next(a for a in report.apps if a.app == "flow-healthy")
    assert _hop(app, "traffic").status == "unavailable"


def test_failing_since_on_bad_pods(ocp_env):
    old = (datetime.now(timezone.utc) - timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
    pods = []
    for p in FLOW_BROKEN_PODS:
        copy = dict(p)
        copy["status"] = dict(p["status"])
        copy["status"]["conditions"] = [
            {"type": "Ready", "status": "False", "lastTransitionTime": old}
        ]
        pods.append(copy)
    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        pods=pods,
    )
    report = AppFlowScanner(client).run()
    app = next(a for a in report.apps if a.app == "flow-broken")
    assert app.change_context is not None
    assert app.change_context.failing_since
    assert "since" in app.change_context.failing_since


def test_change_context_handles_k8s_datetime_timestamps(ocp_env):
    """Regression: live API returns datetime objects via client.to_dict()."""
    ts = datetime.now(timezone.utc) - timedelta(hours=2)
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=FLOW_HEALTHY_PODS,
        deployments=[
            {
                "metadata": {
                    "name": "flow-healthy",
                    "namespace": NS,
                    "creationTimestamp": ts,
                },
                "spec": {"replicas": 2, "template": {"spec": {"containers": [{"name": "app", "image": "img:v1"}]}}},
                "status": {
                    "readyReplicas": 2,
                    "conditions": [
                        {
                            "type": "Progressing",
                            "status": "True",
                            "lastUpdateTime": ts,
                        }
                    ],
                },
            }
        ],
    )
    report = AppFlowScanner(client).run()
    app = next(a for a in report.apps if a.app == "flow-healthy")
    assert app.change_context is not None
    assert app.change_context.last_rollout_at == "2h ago"


def test_apps_flows_api_filter_all_returns_200(monkeypatch, ocp_env):
    """Regression: /api/apps/flows?filter=all must not 500 on datetime timestamps."""
    from app.scanner import app_flows_cache

    app_flows_cache.clear()
    monkeypatch.setattr("app.config.ENABLE_CACHE_FIRST_RUNTIME", False)
    monkeypatch.setattr("app.config.DASHBOARD_SCAN_INTERVAL_SEC", 0)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_DIAG", False)
    ts = datetime.now(timezone.utc) - timedelta(minutes=30)
    monkeypatch.setattr(
        "app.web.server.AppFlowScanner",
        lambda: AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_HEALTHY_ROUTE],
                services=[FLOW_HEALTHY_SERVICE],
                endpoints=[FLOW_HEALTHY_ENDPOINTS],
                pods=FLOW_HEALTHY_PODS,
                deployments=[
                    {
                        "metadata": {"name": "flow-healthy", "namespace": NS, "creationTimestamp": ts},
                        "spec": {"replicas": 2},
                        "status": {
                            "readyReplicas": 2,
                            "conditions": [
                                {"type": "Progressing", "status": "True", "lastUpdateTime": ts}
                            ],
                        },
                    }
                ],
            )
        ),
    )
    from fastapi.testclient import TestClient

    from app.web.server import app as fastapi_app

    res = TestClient(fastapi_app).get("/api/apps/flows?filter=all&refresh=true")
    assert res.status_code == 200
    assert any(a["app"] == "flow-healthy" for a in res.json()["apps"])


def test_probe_disabled_by_default_no_traffic_hop(ocp_env):
    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        pods=FLOW_HEALTHY_PODS,
    )
    report = AppFlowScanner(client).run(probe_routes=False)
    app = next(a for a in report.apps if a.app == "flow-healthy")
    assert not any(h.id == "traffic" for h in app.hops)
