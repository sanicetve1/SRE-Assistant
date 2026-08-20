"""IG1–IG4 — ingress fault correlation tests."""

from __future__ import annotations

import pytest

from app.diagnostic import diagnose
from app.diagnostic.types import HopObservation, InvestigationSnapshot, PlatformSnapshot, PodInfo
from app.scanner.app_flows import AppFlowScanner
from app.scanner.ingress_platform import (
    apply_blast_radius,
    collect_ingress_platform,
    evaluate_ingress_banner,
)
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

HEALTHY_INGRESS_OP = {
    "metadata": {"name": "ingress"},
    "status": {
        "conditions": [
            {"type": "Available", "status": "True"},
            {"type": "Degraded", "status": "False"},
            {"type": "Progressing", "status": "False"},
        ]
    },
}

DEGRADED_INGRESS_OP = {
    "metadata": {"name": "ingress"},
    "status": {
        "conditions": [
            {"type": "Available", "status": "False", "message": "router not available"},
            {"type": "Degraded", "status": "True", "message": "IngressController degraded"},
            {"type": "Progressing", "status": "True"},
        ]
    },
}

PUBLIC_IC_HEALTHY = {
    "metadata": {"name": "default"},
    "spec": {"replicas": 2},
    "status": {
        "replicas": 2,
        "availableReplicas": 2,
        "conditions": [{"type": "Available", "status": "True"}],
    },
}

PUBLIC_IC_DEGRADED = {
    "metadata": {"name": "default"},
    "spec": {"replicas": 3},
    "status": {
        "replicas": 3,
        "availableReplicas": 1,
        "conditions": [{"type": "Available", "status": "False"}],
    },
}

ROUTER_POD_READY = {
    "metadata": {"name": "router-default-0", "namespace": "openshift-ingress"},
    "status": {
        "phase": "Running",
        "conditions": [{"type": "Ready", "status": "True"}],
        "containerStatuses": [{"name": "router", "ready": True}],
    },
}

ROUTER_POD_NOT_READY = {
    "metadata": {"name": "router-default-1", "namespace": "openshift-ingress"},
    "status": {
        "phase": "Running",
        "conditions": [{"type": "Ready", "status": "False"}],
        "containerStatuses": [{"name": "router", "ready": False}],
    },
}


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.CONNECTION_MODE", "external")
    monkeypatch.setattr("app.config.DASHBOARD_INGRESS_CORRELATION", False)
    monkeypatch.setattr("app.config.DASHBOARD_DIAGNOSIS", False)
    monkeypatch.setattr("app.config.DIAGNOSTIC_PLATFORM_CAUSES", False)
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", False)


def test_flag_off_omits_ingress_platform(ocp_env):
    client = FakeClusterClient(
        deny_operators=False,
        cluster_operators=[HEALTHY_INGRESS_OP],
        ingress_controllers=[PUBLIC_IC_HEALTHY],
        pods=FLOW_HEALTHY_PODS + [ROUTER_POD_READY],
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
    )
    report = AppFlowScanner(client).run()
    assert report.ingress_platform is None


def test_collect_healthy_ingress(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DASHBOARD_INGRESS_CORRELATION", True)
    client = FakeClusterClient(
        deny_operators=False,
        cluster_operators=[HEALTHY_INGRESS_OP],
        ingress_controllers=[PUBLIC_IC_HEALTHY],
        pods=[ROUTER_POD_READY, {**ROUTER_POD_READY, "metadata": {"name": "router-default-1", "namespace": "openshift-ingress"}}],
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
    )
    report = AppFlowScanner(client).run()
    assert report.ingress_platform is not None
    assert report.ingress_platform.status == "healthy"
    assert report.ingress_platform.controllers == 1
    assert report.ingress_platform.router_pods_ready == 2


def test_collect_degraded_ingress_and_banner(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DASHBOARD_INGRESS_CORRELATION", True)
    client = FakeClusterClient(
        deny_operators=False,
        cluster_operators=[DEGRADED_INGRESS_OP],
        ingress_controllers=[PUBLIC_IC_DEGRADED],
        pods=FLOW_BROKEN_PODS + [ROUTER_POD_READY, ROUTER_POD_NOT_READY],
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        endpoints=[],
    )
    report = AppFlowScanner(client).run()
    assert report.ingress_platform is not None
    assert report.ingress_platform.status == "degraded"
    assert report.ingress_platform.operator_degraded is True
    assert any(b.title == "Shared ingress degradation" for b in report.namespace_banners)


def test_ingress_cause_scores_high(monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_PLATFORM_CAUSES", True)
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")
    snap = InvestigationSnapshot(
        namespace="ns",
        app="api",
        hops=[
            HopObservation(hop="traffic", status="fail", detail="HTTP 503"),
            HopObservation(hop="pods", status="ok"),
        ],
        pods=[PodInfo(name="api-1", phase="Running", ready=True)],
        platform=PlatformSnapshot(
            ingress_degraded=True,
            ingress_detail="Ingress operator: Degraded",
            ingress_controllers_desired=3,
            ingress_controllers_available=1,
            ingress_router_pods=3,
            ingress_router_pods_ready=1,
        ),
    )
    d = diagnose(snap)
    assert d.root_cause == "ingress_platform_degraded"
    assert d.confidence >= 0.85


def test_blast_radius_counts_correlated_apps():
    summary = collect_ingress_platform(
        FakeClusterClient(
            deny_operators=False,
            cluster_operators=[DEGRADED_INGRESS_OP],
            ingress_controllers=[PUBLIC_IC_DEGRADED],
            pods=[ROUTER_POD_NOT_READY],
        )
    )
    assert summary.status == "degraded"
    apps = [
        {
            "app": "a",
            "namespace": "ns1",
            "has_route": True,
            "overall_status": "fail",
            "hops": [{"id": "traffic", "status": "fail"}],
            "diagnosis": {"root_cause": "traffic_http_error"},
        },
        {
            "app": "b",
            "namespace": "ns2",
            "has_route": True,
            "overall_status": "fail",
            "hops": [{"id": "route", "status": "fail"}],
        },
        {
            "app": "ok",
            "namespace": "ns1",
            "has_route": True,
            "overall_status": "pass",
            "hops": [{"id": "traffic", "status": "pass"}],
        },
    ]
    annotated = apply_blast_radius(summary, apps=apps)
    assert annotated.affected_apps == 2
    assert annotated.affected_namespaces == 2
    assert annotated.affected_routes == 2
    banner = evaluate_ingress_banner(annotated, apps=apps)
    assert banner is not None
    assert banner["title"] == "Shared ingress degradation"
    assert banner["affected_apps"] == 2
