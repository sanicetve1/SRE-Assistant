"""Phase E2 — load-path hardening (TC-E2-*)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.scanner import app_flows_cache as cache
from app.scanner.app_flows import AppFlowScanner
from app.scanner.app_flows_summary import project_summary_report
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


def _cluster():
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


def test_light_scan_skips_enrichment_for_pass(ocp_env):  # TC-E2-01
    report = AppFlowScanner(_cluster()).run(light=True)
    healthy = next(a for a in report.apps if a.app == "flow-healthy")
    assert healthy.overall_status == "pass"
    assert healthy.enrichment is None


def test_light_scan_enriches_failing(ocp_env):  # TC-E2-02
    report = AppFlowScanner(_cluster()).run(light=True)
    broken = next(a for a in report.apps if a.app == "flow-broken")
    assert broken.overall_status in {"fail", "warn"}
    assert broken.enrichment is not None


def test_summary_cache_hit_no_second_scan(ocp_env, monkeypatch):  # TC-E2-03
    calls = {"n": 0}
    real_scanner = AppFlowScanner

    class _Counting:
        def run(self, **kwargs):
            calls["n"] += 1
            return real_scanner(_cluster()).run(**kwargs)

    monkeypatch.setattr(srv, "AppFlowScanner", _Counting)
    client = TestClient(srv.app)
    url = f"/api/apps/flows?namespace={NS}&filter=all&view=summary"
    first = client.get(url)
    second = client.get(url)
    assert first.status_code == 200
    assert second.status_code == 200
    assert calls["n"] == 1
    assert second.json().get("_cache", {}).get("cache_hit") is True


def test_hundred_summary_items_lightweight():  # TC-E2-04
    apps = []
    for i in range(100):
        apps.append(
            {
                "app": f"app-{i}",
                "namespace": NS,
                "workload_kind": "Deployment",
                "has_route": False,
                "overall_status": "pass" if i % 10 else "fail",
                "hops": [
                    {
                        "id": "pods",
                        "label": "Pods",
                        "status": "fail" if i % 10 == 0 else "pass",
                        "detail": "x" * 200,
                        "evidence": [{"label": "e", "value": "v" * 100}],
                        "commands": [],
                    }
                ],
                "enrichment": {
                    "pods": [{"name": f"p-{j}"} for j in range(5)],
                    "startup_triage": {"top_reason": "boom", "log_snippets": ["x" * 500]},
                },
                "diagnosis": {"root_cause": "crash_loop", "failing_hop": "pods", "evidence": ["y" * 300]},
                "investigate_seed": {"blob": "z" * 400},
            }
        )
    full = {
        "generated_at": "t",
        "connection_mode": "external",
        "apps": apps,
        "summary": {"pass": 90, "fail": 10},
        "namespace_platform": [],
        "cluster_capacity": None,
    }
    summary = project_summary_report(full)
    for item in summary["apps"]:
        assert "enrichment" not in item
        assert "hops" not in item
        assert "diagnosis" not in item
    full_size = len(json.dumps(full))
    summary_size = len(json.dumps(summary))
    assert summary_size < full_size // 5
    assert len(summary["apps"]) == 100


def test_namespace_in_cache_key(ocp_env, monkeypatch):  # regression
    monkeypatch.setattr(srv, "AppFlowScanner", lambda: AppFlowScanner(_cluster()))
    client = TestClient(srv.app)
    a = client.get(f"/api/apps/flows?namespace={NS}&filter=all&view=full")
    assert a.status_code == 200
    peeked = cache.peek(NS, "all", None, variant="full")
    assert peeked is not None
    assert cache.peek("other-ns", "all", None, variant="full") is None
