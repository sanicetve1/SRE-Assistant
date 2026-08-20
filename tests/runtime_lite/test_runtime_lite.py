"""Production Runtime Lite tests (P8)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.runtime.memory_provider import MemoryCacheProvider
from app.runtime.metrics import runtime_metrics
from app.runtime.namespace_cache import NamespaceReportCache, report_key
from app.runtime.service import get_flows_report
from app.scanner import app_flows_cache as cache
from app.scanner.app_flows import AppFlowScanner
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
def _reset(monkeypatch):
    cache.clear()
    runtime_metrics.reset()
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.CONNECTION_MODE", "external")
    monkeypatch.setattr("app.config.DASHBOARD_PROBE_ROUTES", False)
    monkeypatch.setattr("app.config.DASHBOARD_SCAN_INTERVAL_SEC", 60)
    monkeypatch.setattr("app.config.ENABLE_CACHE_FIRST_RUNTIME", False)
    monkeypatch.setattr("app.config.ENABLE_SMART_ENRICHMENT", False)
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)
    monkeypatch.setattr("app.config.DASHBOARD_DIAGNOSIS", False)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_DIAG", False)
    yield
    cache.clear()
    runtime_metrics.reset()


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


def test_memory_provider_roundtrip():
    p = MemoryCacheProvider()
    p.set("a", {"x": 1})
    assert p.get("a") == {"x": 1}
    assert p.exists("a")
    p.delete("a")
    assert p.get("a") is None


def test_namespace_cache_isolation():
    store = NamespaceReportCache(MemoryCacheProvider())
    k1 = report_key("ns-a", "all", None, "full")
    k2 = report_key("ns-b", "all", None, "full")
    store.put_entry(k1, {"apps": [{"app": "a"}]})
    store.put_entry(k2, {"apps": [{"app": "b"}]})
    assert store.get_entry(k1)["report"]["apps"][0]["app"] == "a"
    assert store.get_entry(k2)["report"]["apps"][0]["app"] == "b"


def test_flag_off_get_report_still_scans(monkeypatch):
    calls = {"n": 0}

    def scan():
        calls["n"] += 1
        return {"apps": [], "generated_at": "t"}

    monkeypatch.setattr("app.config.ENABLE_CACHE_FIRST_RUNTIME", False)
    monkeypatch.setattr("app.config.DASHBOARD_SCAN_INTERVAL_SEC", 0)
    get_flows_report(scan, namespace=NS, app_filter="all", probe=None)
    get_flows_report(scan, namespace=NS, app_filter="all", probe=None)
    assert calls["n"] == 2


def test_cache_first_stale_does_not_rescan(monkeypatch):
    calls = {"n": 0}
    enqueued = {"n": 0}

    def scan():
        calls["n"] += 1
        return {"apps": [{"app": "x", "namespace": NS}], "generated_at": "t"}

    def enqueue(*_a, **_k):
        enqueued["n"] += 1

    monkeypatch.setattr("app.config.ENABLE_CACHE_FIRST_RUNTIME", True)
    monkeypatch.setattr("app.config.DASHBOARD_SCAN_INTERVAL_SEC", 1)
    # Warm
    get_flows_report(scan, namespace=NS, app_filter="all", probe=None, refresh=True)
    assert calls["n"] == 1
    # Fresh hit
    out = get_flows_report(
        scan,
        namespace=NS,
        app_filter="all",
        probe=None,
        enqueue_refresh=enqueue,
    )
    assert out["_cache"]["cache_hit"] is True
    assert calls["n"] == 1
    # Expire TTL
    entry = cache.peek_entry(NS, "all", None, "full")
    assert entry is not None
    entry["ts"] = time.monotonic() - 10
    out2 = get_flows_report(
        scan,
        namespace=NS,
        app_filter="all",
        probe=None,
        enqueue_refresh=enqueue,
    )
    assert out2["_cache"]["cache_hit"] is True
    assert out2["_cache"]["stale_reason"] == "ttl_expired"
    assert out2["_cache"]["refresh_enqueued"] is True
    assert calls["n"] == 1  # no sync rescan on stale
    assert enqueued["n"] == 1


def test_smart_enrichment_skips_pass(monkeypatch):
    monkeypatch.setattr("app.config.ENABLE_SMART_ENRICHMENT", True)
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)
    report = AppFlowScanner(_cluster()).run(light=False)
    healthy = next(a for a in report.apps if a.app == "flow-healthy")
    broken = next(a for a in report.apps if a.app == "flow-broken")
    assert healthy.overall_status == "pass"
    assert healthy.enrichment is None
    assert broken.enrichment is not None


def test_runtime_endpoints(monkeypatch):
    monkeypatch.setattr("app.config.ENABLE_CACHE_FIRST_RUNTIME", True)
    real = AppFlowScanner

    def _factory(*_a, **_k):
        return real(_cluster())

    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    monkeypatch.setattr("app.scanner.app_flows.AppFlowScanner", _factory)

    client = TestClient(srv.app)
    r = client.get("/api/runtime")
    assert r.status_code == 200
    body = r.json()
    assert "cache_hits" in body
    assert "workers" in body

    refresh = client.post(f"/api/runtime/refresh/{NS}")
    assert refresh.status_code == 200
    assert "apps" in refresh.json()

    flows = client.get(f"/api/apps/flows?namespace={NS}&view=summary")
    assert flows.status_code == 200
    flows2 = client.get(f"/api/apps/flows?namespace={NS}&view=summary")
    assert flows2.status_code == 200
    assert flows2.json().get("_cache", {}).get("cache_hit") is True


def test_filter_report_to_namespace_drops_other_ns_apps():
    from app.runtime.service import filter_report_to_namespace

    report = {
        "apps": [
            {"app": "a", "namespace": "ns-a", "overall_status": "pass"},
            {"app": "b", "namespace": "ns-b", "overall_status": "fail"},
            {"app": "c", "namespace": "ns-a", "overall_status": "warn"},
        ],
        "summary": {"pass": 1, "fail": 1, "warn": 1},
        "namespace_platform": [
            {"namespace": "ns-a", "pod_count": 2},
            {"namespace": "ns-b", "pod_count": 1},
        ],
        "namespace_banners": [
            {"namespace": "ns-b", "message": "quota"},
        ],
    }
    filtered = filter_report_to_namespace(report, "ns-a")
    assert [a["app"] for a in filtered["apps"]] == ["a", "c"]
    assert filtered["summary"] == {"pass": 1, "warn": 1}
    assert filtered["namespace_platform"] == [{"namespace": "ns-a", "pod_count": 2}]
    assert filtered["namespace_banners"] == []


def test_api_namespace_query_never_returns_other_ns(monkeypatch):
    """Stale multi-ns cache must not leak apps when ?namespace= is set."""
    monkeypatch.setattr("app.config.ENABLE_CACHE_FIRST_RUNTIME", True)
    monkeypatch.setattr("app.config.DASHBOARD_SCAN_INTERVAL_SEC", 60)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_DIAG", False)

    mixed = {
        "generated_at": "2026-01-01T00:00:00Z",
        "connection_mode": "external",
        "apps": [
            {"app": "keep", "namespace": NS, "overall_status": "pass", "hops": []},
            {"app": "leak", "namespace": "other-ns", "overall_status": "fail", "hops": []},
        ],
        "summary": {"pass": 1, "fail": 1},
    }
    cache.store(namespace=NS, app_filter="all", probe=None, report=mixed, variant="full")

    client = TestClient(srv.app)
    body = client.get(f"/api/apps/flows?namespace={NS}&filter=all").json()
    assert all(a["namespace"] == NS for a in body["apps"])
    assert [a["app"] for a in body["apps"]] == ["keep"]
    assert body["summary"] == {"pass": 1}
