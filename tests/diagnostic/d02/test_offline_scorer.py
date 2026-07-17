"""Phase D02 — offline diagnose() against Tier-1 fixtures (TC-D02-*)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.diagnostic import diagnose
from app.diagnostic.catalog import get_default_catalog, reset_default_catalog
from app.diagnostic.types import (
    HopObservation,
    InvestigationSnapshot,
    PodInfo,
    WorkloadInfo,
)
from app.diagnostic.walker import first_active_hop

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


def _load(name: str) -> InvestigationSnapshot:
    data = json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return InvestigationSnapshot.model_validate(data)


def test_flow_broken_config():
    snap = _load("flow-broken-config")
    d = diagnose(snap)
    assert d.root_cause == "config_key_missing"
    assert d.confidence >= 0.85
    assert d.status == "complete"
    assert any("delete pod" in a.command for a in d.operator_actions)


def test_flow_degraded_scaled_zero_uses_sts():
    snap = _load("flow-degraded-scaled-zero")
    d = diagnose(snap)
    assert d.root_cause == "scaled_to_zero"
    assert d.status == "complete"
    assert any("oc scale sts/flow-degraded" in a.command for a in d.operator_actions)
    assert not any("oc scale deploy/" in a.command for a in d.operator_actions)


def test_no_pods_deploy_zero_uses_deploy():
    snap = _load("no-pods-deploy-zero")
    d = diagnose(snap)
    assert d.root_cause == "scaled_to_zero"
    assert any("oc scale deploy/web" in a.command for a in d.operator_actions)


def test_image_pull():
    snap = _load("image-pull")
    d = diagnose(snap)
    assert d.root_cause == "image_pull"
    assert d.status == "complete"


def test_flow_healthy():
    snap = _load("flow-healthy")
    d = diagnose(snap)
    assert d.root_cause == "healthy"
    assert d.failing_hop is None
    assert d.status == "complete"
    # Must not invent a failure cause
    assert d.root_cause not in {
        "scaled_to_zero",
        "config_key_missing",
        "image_pull",
        "no_pods",
    }


def test_endpoints_fail_pods_unknown_needs_probe():
    snap = InvestigationSnapshot(
        namespace="team-a",
        app="payment-api",
        hops=[
            HopObservation(hop="route", status="ok"),
            HopObservation(hop="service", status="ok"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
        ],
        pods=[],
        workload=None,
    )
    d = diagnose(snap)
    assert d.status == "needs_probe"
    assert d.next_probe is not None
    assert d.next_probe.tool == "pods_list"


def test_probe_merge_then_complete():
    snap = InvestigationSnapshot(
        namespace="team-a",
        app="payment-api",
        hops=[
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
            HopObservation(hop="pods", status="unknown"),
        ],
        pods=[],
    )
    first = diagnose(snap)
    assert first.status == "needs_probe"

    snap.pods = [
        PodInfo(
            name="payment-api-x",
            phase="Pending",
            ready=False,
            symptoms=["CreateContainerConfigError"],
        )
    ]
    snap.hops = [
        HopObservation(hop="endpoints", status="fail", detail="0 ready"),
        HopObservation(hop="pods", status="fail", detail="config error"),
        HopObservation(hop="container", status="fail", detail="CreateContainerConfigError"),
    ]
    snap.events = []  # symptoms alone enough
    second = diagnose(snap)
    assert second.status == "complete"
    assert second.root_cause == "config_key_missing"


def test_desired_gt_zero_zero_pods_not_scaled_to_zero():
    snap = InvestigationSnapshot(
        namespace="app-backend",
        app="web",
        hops=[
            HopObservation(hop="endpoints", status="fail"),
            HopObservation(hop="pods", status="fail", detail="No pods"),
            HopObservation(hop="workload", status="warn"),
        ],
        workload=WorkloadInfo(kind="Deployment", name="web", desired=2, ready=0),
        pods=[],
    )
    d = diagnose(snap)
    assert d.root_cause != "scaled_to_zero"
    assert d.root_cause == "no_pods"


def test_skip_ok_route_service():
    snap = _load("flow-degraded-scaled-zero")
    hop, status = first_active_hop(snap)
    assert hop == "endpoints"
    assert status == "fail"


def test_catalog_lists_tier1_ids():
    reset_default_catalog()
    ids = get_default_catalog().list_ids()
    for required in (
        "scaled_to_zero",
        "no_pods",
        "config_key_missing",
        "image_pull",
        "crash_loop",
        "readiness_failing",
        "traffic_http_error",
        "selector_mismatch",
        "healthy",
    ):
        assert required in ids


def test_flow_degraded_readiness_traffic_cause():
    snap = _load("flow-degraded-readiness")
    d = diagnose(snap)
    assert d.root_cause == "traffic_http_error"
    assert d.status == "complete"


def test_all_tier1_fixtures_match_expected():
    for name in (
        "flow-broken-config",
        "flow-degraded-scaled-zero",
        "flow-degraded-readiness",
        "flow-healthy",
        "no-pods-deploy-zero",
        "image-pull",
    ):
        snap = _load(name)
        d = diagnose(snap)
        assert d.root_cause == snap.expected_root_cause, (
            f"{name}: got {d.root_cause}, expected {snap.expected_root_cause}"
        )
        assert d.status == "complete"


def test_no_agent_node_imports():
    root = Path(__file__).resolve().parents[2] / "app" / "agent" / "nodes"
    for path in root.glob("*.py"):
        assert "app.diagnostic" not in path.read_text(encoding="utf-8")
