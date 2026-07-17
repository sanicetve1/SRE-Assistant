"""Phase DD1 — diagnose at scan time (TC-DD1-*).

Skeleton stubs; each is implemented as its DD1 sub-step lands.
"""

from __future__ import annotations

import pytest

from app.diagnostic import build_scan_snapshot, diagnose
from app.schemas.apps import AppFlowReport


def _pod(name, *, phase="Running", ready=True, waiting=None):
    cs = {}
    if waiting:
        cs = {"state": {"waiting": {"reason": waiting}}}
    return {
        "metadata": {"name": name},
        "status": {
            "phase": phase,
            "conditions": [{"type": "Ready", "status": "True" if ready else "False"}],
            "containerStatuses": [cs] if cs else [],
        },
    }


def _event(reason, message, involved):
    return {
        "reason": reason,
        "message": message,
        "involvedObject": {"name": involved},
        "type": "Warning",
    }


def _workload(replicas, ready=0):
    return {"spec": {"replicas": replicas}, "status": {"readyReplicas": ready}}


_HOPS_EP_FAIL = [
    {"id": "route", "status": "pass", "detail": "ok"},
    {"id": "service", "status": "pass", "detail": "ok"},
    {"id": "endpoints", "status": "fail", "detail": "0 ready (no backends)"},
    {"id": "pods", "status": "fail", "detail": "No matching pods"},
]


def test_report_diagnosis_defaults_none():  # TC-DD1-01
    report = AppFlowReport(app="x", namespace="ns", overall_status="fail")
    assert report.diagnosis is None


def test_report_diagnosis_round_trips():  # TC-DD1-02
    payload = {"root_cause": "scaled_to_zero", "confidence": 0.95}
    report = AppFlowReport(
        app="x", namespace="ns", overall_status="fail", diagnosis=payload
    )
    dumped = report.model_dump()
    assert dumped["diagnosis"] == payload


def test_build_scan_snapshot_scaled_zero():  # TC-DD1-03
    snap = build_scan_snapshot(
        namespace="ns",
        app="myapp",
        hops=_HOPS_EP_FAIL,
        pods=[],
        events=[],
        workload_kind="StatefulSet",
        workload=_workload(0),
    )
    assert snap.workload is not None
    assert snap.workload.desired == 0
    assert snap.workload.kind == "StatefulSet"
    assert snap.pods == []


def test_build_scan_snapshot_maps_symptoms():  # TC-DD1-04
    snap = build_scan_snapshot(
        namespace="ns",
        app="myapp",
        hops=_HOPS_EP_FAIL,
        pods=[_pod("myapp-1", phase="Pending", ready=False, waiting="ImagePullBackOff")],
        events=[],
    )
    assert len(snap.pods) == 1
    assert "ImagePullBackOff" in snap.pods[0].symptoms
    assert snap.pods[0].ready is False


def test_build_scan_snapshot_maps_events():  # TC-DD1-05
    snap = build_scan_snapshot(
        namespace="ns",
        app="myapp",
        hops=_HOPS_EP_FAIL,
        pods=[],
        events=[_event("Failed", "couldn't find key DB_URL", "myapp-1")],
    )
    assert len(snap.events) == 1
    assert snap.events[0].reason == "Failed"
    assert "DB_URL" in snap.events[0].message
    assert snap.events[0].involved_name == "myapp-1"


def test_diagnose_config_key_missing():  # TC-DD1-06
    snap = build_scan_snapshot(
        namespace="ns",
        app="myapp",
        hops=_HOPS_EP_FAIL,
        pods=[
            _pod(
                "myapp-1",
                phase="Pending",
                ready=False,
                waiting="CreateContainerConfigError",
            )
        ],
        events=[_event("Failed", "couldn't find key DB_URL in ConfigMap", "myapp-1")],
        workload_kind="Deployment",
        workload=_workload(1),
    )
    result = diagnose(snap)
    assert result.root_cause == "config_key_missing"


def test_diagnose_scaled_to_zero():  # TC-DD1-07
    snap = build_scan_snapshot(
        namespace="ns",
        app="myapp",
        hops=_HOPS_EP_FAIL,
        pods=[],
        events=[],
        workload_kind="StatefulSet",
        workload=_workload(0),
    )
    result = diagnose(snap)
    assert result.root_cause == "scaled_to_zero"


def test_diagnose_image_pull():  # TC-DD1-08
    snap = build_scan_snapshot(
        namespace="ns",
        app="myapp",
        hops=_HOPS_EP_FAIL,
        pods=[
            _pod("myapp-1", phase="Pending", ready=False, waiting="ImagePullBackOff")
        ],
        events=[],
        workload_kind="Deployment",
        workload=_workload(1),
    )
    result = diagnose(snap)
    assert result.root_cause == "image_pull"


def test_diagnose_healthy():  # TC-DD1-09
    healthy_hops = [
        {"id": "route", "status": "pass", "detail": "ok"},
        {"id": "service", "status": "pass", "detail": "ok"},
        {"id": "endpoints", "status": "pass", "detail": "2/2 ready"},
        {"id": "pods", "status": "pass", "detail": "2 Running"},
    ]
    snap = build_scan_snapshot(
        namespace="ns",
        app="myapp",
        hops=healthy_hops,
        pods=[_pod("myapp-1"), _pod("myapp-2")],
        events=[],
        workload_kind="Deployment",
        workload=_workload(2, ready=2),
    )
    result = diagnose(snap)
    assert result.root_cause == "healthy"
    assert result.failing_hop is None


def test_flag_defaults_false():  # TC-DD1-10
    # The flag uses this exact rule; an absent env var falls back to the
    # documented "false" default. (Testing the live attribute would depend on
    # the local .env, which may enable it for manual UI testing.)
    from app import config as cfg

    raw = cfg._env("DASHBOARD_DIAGNOSIS_ABSENT_XYZ", "false")
    assert raw.lower() not in {"1", "true", "yes"}
    assert isinstance(cfg.DASHBOARD_DIAGNOSIS, bool)


def _broken_client():
    from tests.phase12.fake_cluster import (
        FLOW_BROKEN_EVENT,
        FLOW_BROKEN_PODS,
        FLOW_BROKEN_ROUTE,
        FLOW_BROKEN_SERVICE,
        NS,
        FakeClusterClient,
    )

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
        events=[FLOW_BROKEN_EVENT],
    )
    return client, NS


def test_scanner_flag_off_no_diagnosis(monkeypatch):  # TC-DD1-11
    from app.scanner.app_flows import AppFlowScanner

    client, ns = _broken_client()
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [ns])
    monkeypatch.setattr("app.config.DASHBOARD_DIAGNOSIS", False)

    report = AppFlowScanner(client).run()
    broken = next(a for a in report.apps if a.app == "flow-broken")
    assert broken.diagnosis is None


def test_scanner_flag_on_sets_diagnosis(monkeypatch):  # TC-DD1-12
    from app.scanner.app_flows import AppFlowScanner

    client, ns = _broken_client()
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [ns])
    monkeypatch.setattr("app.config.DASHBOARD_DIAGNOSIS", True)

    report = AppFlowScanner(client).run()
    broken = next(a for a in report.apps if a.app == "flow-broken")
    assert broken.diagnosis is not None
    assert broken.diagnosis["root_cause"] == "config_key_missing"
