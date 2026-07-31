"""Phase DD3 — cache + scheduled scan + manual trigger (TC-DD3-*).

Skeleton stubs; implemented as DD3 sub-steps land.
"""

from __future__ import annotations

import asyncio

import pytest

from app.scanner import app_flows_cache as cache


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _counter_scan():
    calls = {"n": 0}

    def scan():
        calls["n"] += 1
        return {"apps": [], "call": calls["n"]}

    return scan, calls


def test_empty_cache_scans_and_stores():  # TC-DD3-01
    scan, calls = _counter_scan()
    report = cache.get_report(
        scan, namespace=None, app_filter="all", probe=None, ttl_sec=60
    )
    assert calls["n"] == 1
    assert report["call"] == 1
    assert cache.peek(None, "all", None) is not None


def test_fresh_cache_served_without_scan():  # TC-DD3-02
    scan, calls = _counter_scan()
    kw = dict(namespace=None, app_filter="all", probe=None, ttl_sec=60)
    cache.get_report(scan, **kw)
    cache.get_report(scan, **kw)
    assert calls["n"] == 1  # second call served from cache


def test_cache_metadata_present_and_updates():
    scan, _ = _counter_scan()
    kw = dict(namespace=None, app_filter="all", probe=None, ttl_sec=60)
    first = cache.get_report(scan, **kw)
    second = cache.get_report(scan, **kw)
    assert "_cache" in first
    assert first["_cache"]["cache_hit"] is False
    assert "_cache" in second
    assert second["_cache"]["cache_hit"] is True


def test_refresh_forces_scan():  # TC-DD3-03
    scan, calls = _counter_scan()
    kw = dict(namespace=None, app_filter="all", probe=None, ttl_sec=60)
    cache.get_report(scan, **kw)
    cache.get_report(scan, refresh=True, **kw)
    assert calls["n"] == 2


def test_interval_zero_scans_live_each_time():  # TC-DD3-06
    scan, calls = _counter_scan()
    kw = dict(namespace=None, app_filter="all", probe=None, ttl_sec=0)
    cache.get_report(scan, **kw)
    cache.get_report(scan, **kw)
    assert calls["n"] == 2  # ttl 0 = no cache serving


def test_store_and_peek():  # TC-DD3-07 (background scan populates cache)
    cache.store(
        namespace=None, app_filter="all", probe=None, report={"apps": [], "src": "bg"}
    )
    peeked = cache.peek(None, "all", None)
    assert peeked == {"apps": [], "src": "bg"}


class _FakeScanner:
    def __init__(self, report):
        self._report = report

    def __call__(self, *a, **k):
        return self

    def run(self, **k):
        report = self._report

        class _R:
            def model_dump(self_inner):
                return report

        return _R()


class _BoomScanner:
    def __call__(self, *a, **k):
        return self

    def run(self, **k):
        raise RuntimeError("cluster down")


async def test_scheduled_loop_refreshes_cache(monkeypatch):  # TC-DD3-05
    from app.web import server as srv

    monkeypatch.setattr(srv, "AppFlowScanner", _FakeScanner({"apps": [], "src": "loop"}))
    task = asyncio.create_task(srv._scheduled_scan_loop(0.01))
    try:
        for _ in range(100):
            if cache.peek(None, "all", None) is not None:
                break
            await asyncio.sleep(0.01)
    finally:
        task.cancel()
        try:
            await task
        except BaseException:
            pass
    assert cache.peek(None, "all", None) == {"apps": [], "src": "loop"}


async def test_scheduled_loop_keeps_cache_on_error(monkeypatch):  # TC-DD3-07
    from app.web import server as srv

    cache.store(namespace=None, app_filter="all", probe=None, report={"src": "prior"})
    monkeypatch.setattr(srv, "AppFlowScanner", _BoomScanner())
    task = asyncio.create_task(srv._scheduled_scan_loop(0.01))
    try:
        await asyncio.sleep(0.05)
    finally:
        task.cancel()
        try:
            await task
        except BaseException:
            pass
    assert cache.peek(None, "all", None) == {"src": "prior"}


def test_manual_scan_endpoint(monkeypatch):  # TC-DD3-08
    from fastapi.testclient import TestClient

    from app.scanner.app_flows import AppFlowScanner
    from app.web import server as srv
    from tests.phase12.fake_cluster import (
        FLOW_BROKEN_ROUTE,
        FLOW_BROKEN_SERVICE,
        FLOW_BROKEN_PODS,
        NS,
        FakeClusterClient,
    )

    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])

    def _factory():
        return AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_BROKEN_ROUTE],
                services=[FLOW_BROKEN_SERVICE],
                pods=FLOW_BROKEN_PODS,
            )
        )

    monkeypatch.setattr(srv, "AppFlowScanner", _factory)
    res = TestClient(srv.app).post("/api/apps/scan")
    assert res.status_code == 200
    body = res.json()
    assert any(a["app"] == "flow-broken" for a in body["apps"])


def test_manual_app_refresh_endpoint(monkeypatch):
    from fastapi.testclient import TestClient

    from app.scanner.app_flows import AppFlowScanner
    from app.web import server as srv
    from tests.phase12.fake_cluster import (
        FLOW_BROKEN_EVENT,
        FLOW_BROKEN_PODS,
        FLOW_BROKEN_ROUTE,
        FLOW_BROKEN_SERVICE,
        NS,
        FakeClusterClient,
    )

    broken_endpoints = {
        "metadata": {"name": "flow-broken", "namespace": NS},
        "subsets": [{"addresses": [{"ip": "10.0.0.7"}, {"ip": "10.0.0.8"}]}],
    }

    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.DASHBOARD_SCAN_INTERVAL_SEC", 60)

    def _factory_fail():
        return AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_BROKEN_ROUTE],
                services=[FLOW_BROKEN_SERVICE],
                pods=FLOW_BROKEN_PODS,
                endpoints=[broken_endpoints],
                events=[FLOW_BROKEN_EVENT],
            )
        )

    def _factory_pass():
        healthy_broken_pods = [
            {
                **pod,
                "metadata": {
                    **pod["metadata"],
                    "labels": {"app": "flow-broken"},
                    "name": f"flow-broken-ok-{idx}",
                },
            }
            for idx, pod in enumerate(FLOW_BROKEN_PODS, start=1)
        ]
        for pod in healthy_broken_pods:
            pod["status"] = {
                "phase": "Running",
                "conditions": [{"type": "Ready", "status": "True"}],
                "containerStatuses": [{"name": "app", "ready": True, "state": {"running": {}}}],
            }
        return AppFlowScanner(
            FakeClusterClient(
                routes=[FLOW_BROKEN_ROUTE],
                services=[FLOW_BROKEN_SERVICE],
                pods=healthy_broken_pods,
                endpoints=[broken_endpoints],
                events=[],
            )
        )

    monkeypatch.setattr(srv, "AppFlowScanner", _factory_fail)
    client = TestClient(srv.app)
    baseline = client.get(f"/api/apps/flows?namespace={NS}&filter=all")
    assert baseline.status_code == 200
    app0 = next(a for a in baseline.json()["apps"] if a["app"] == "flow-broken")
    assert app0["overall_status"] in {"fail", "warn"}

    monkeypatch.setattr(srv, "AppFlowScanner", _factory_pass)
    refreshed = client.post(
        f"/api/apps/scan/app?namespace={NS}&filter=all&app=flow-broken"
    )
    assert refreshed.status_code == 200
    body = refreshed.json()
    updated = next(a for a in body["apps"] if a["app"] == "flow-broken")
    pods_hop = next(h for h in updated["hops"] if h["id"] == "pods")
    assert pods_hop["status"] == "pass"
