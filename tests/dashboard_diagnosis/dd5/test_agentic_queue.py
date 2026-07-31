"""AD1 — agentic deep-diagnosis queue wiring."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest


def test_agentic_diag_status_attached_for_failed_app(monkeypatch):
    from app.scanner.app_flows import AppFlowScanner
    from app.web import server as srv
    from tests.phase12.fake_cluster import (
        FLOW_BROKEN_PODS,
        FLOW_BROKEN_ROUTE,
        FLOW_BROKEN_SERVICE,
        NS,
        FakeClusterClient,
    )

    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_DIAG", True)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_AUTO_ENQUEUE", True)
    srv.agentic_diag_manager._jobs.clear()
    while not srv.agentic_diag_manager._queue.empty():
        srv.agentic_diag_manager._queue.get_nowait()
        srv.agentic_diag_manager._queue.task_done()

    def _factory():
        return AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_BROKEN_ROUTE],
                services=[FLOW_BROKEN_SERVICE],
                endpoints=[],
                pods=FLOW_BROKEN_PODS,
            )
        )

    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    body = TestClient(srv.app).get(f"/api/apps/flows?namespace={NS}&filter=all").json()
    app = next(a for a in body["apps"] if a["app"] == "flow-broken")
    diag = app.get("agentic_diag")
    assert diag is not None
    assert diag.get("enabled") is True
    assert diag.get("status") in {"queued", "running", "complete"}


def test_agentic_mcp_budget_exhaustion(monkeypatch):
    import asyncio

    from app.web import server as srv
    from app.agentic_diag.manager import _Job

    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 1)
    job = _Job(
        key="k",
        scan_id="s",
        namespace="ns",
        app="a",
        overall_status="fail",
        app_payload={"hops": [], "enrichment": {}},
    )
    with pytest.raises(RuntimeError, match="budget"):
        asyncio.run(srv.agentic_diag_manager._simulate_diag(job))


def test_agentic_shared_snapshot_used(monkeypatch):
    import asyncio

    from app.web import server as srv
    from app.agentic_diag.manager import _Job

    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)
    job = _Job(
        key="k2",
        scan_id="s2",
        namespace="ns",
        app="a",
        overall_status="fail",
        app_payload={"hops": [], "enrichment": {}},
        shared_evidence={"failed_apps": 2, "namespace_count": 1, "network_policy_total": 7},
    )
    findings = asyncio.run(srv.agentic_diag_manager._simulate_diag(job))
    assert any(
        any(ev.get("source") == "shared_snapshot" for ev in (f.get("evidence") or []))
        for f in findings
    )


def test_agentic_redis_store_graceful_when_disabled(monkeypatch):
    from app.agentic_diag.redis_store import RedisJobStore

    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_USE_REDIS", False)
    store = RedisJobStore()
    assert store.active is False
    store.write_job("k", {"x": 1})


def test_agentic_metrics_endpoint():
    from app.web import server as srv

    body = TestClient(srv.app).get("/api/apps/agentic/metrics").json()
    assert "queue_depth" in body
    assert "jobs_tracked" in body
    assert "redis_active" in body


def test_agentic_manual_run_endpoint(monkeypatch):
    from app.scanner.app_flows import AppFlowScanner
    from app.web import server as srv
    from tests.phase12.fake_cluster import (
        FLOW_BROKEN_PODS,
        FLOW_BROKEN_ROUTE,
        FLOW_BROKEN_SERVICE,
        NS,
        FakeClusterClient,
    )

    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_DIAG", True)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_AUTO_ENQUEUE", False)
    srv.agentic_diag_manager._jobs.clear()

    def _factory():
        return AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_BROKEN_ROUTE],
                services=[FLOW_BROKEN_SERVICE],
                endpoints=[],
                pods=FLOW_BROKEN_PODS,
            )
        )

    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    client = TestClient(srv.app)
    res = client.post(f"/api/apps/agentic/run?namespace={NS}&filter=all&app=flow-broken")
    assert res.status_code == 200
    body = res.json()
    app = next(a for a in body["apps"] if a["app"] == "flow-broken")
    assert app.get("agentic_diag", {}).get("status") in {"queued", "running", "complete", "needs_approval"}


def test_agentic_status_survives_new_generated_at(monkeypatch):
    from app.scanner.app_flows import AppFlowScanner
    from app.web import server as srv
    from tests.phase12.fake_cluster import (
        FLOW_BROKEN_PODS,
        FLOW_BROKEN_ROUTE,
        FLOW_BROKEN_SERVICE,
        NS,
        FakeClusterClient,
    )

    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_DIAG", True)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_AUTO_ENQUEUE", False)
    monkeypatch.setattr("app.config.DASHBOARD_SCAN_INTERVAL_SEC", 0)
    srv.agentic_diag_manager._jobs.clear()
    srv.agentic_diag_manager._latest_by_app.clear()

    def _factory():
        return AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_BROKEN_ROUTE],
                services=[FLOW_BROKEN_SERVICE],
                endpoints=[],
                pods=FLOW_BROKEN_PODS,
            )
        )

    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    client = TestClient(srv.app)
    run = client.post(f"/api/apps/agentic/run?namespace={NS}&filter=all&app=flow-broken")
    assert run.status_code == 200
    body = client.get(f"/api/apps/flows?namespace={NS}&filter=all").json()
    app = next(a for a in body["apps"] if a["app"] == "flow-broken")
    assert app.get("agentic_diag") is not None


def test_agentic_audits_endpoint():
    from app.web import server as srv

    body = TestClient(srv.app).get("/api/apps/agentic/audits?limit=5").json()
    assert "items" in body
