"""PD3 — two-pass platform scoring when pods OK but traffic/endpoints fail."""

from __future__ import annotations

import pytest

from app.diagnostic import diagnose
from app.diagnostic.scorer import score_all
from app.diagnostic.types import HopObservation, InvestigationSnapshot, PlatformSnapshot, PodInfo


@pytest.fixture(autouse=True)
def enable_platform_causes(monkeypatch):
    monkeypatch.setenv("DIAGNOSTIC_PLATFORM_CAUSES", "true")
    import importlib

    import app.config as cfg

    importlib.reload(cfg)


def test_platform_pass_prefers_network_policy_over_weak_selector():
    snap = InvestigationSnapshot(
        namespace="ns",
        app="api",
        hops=[
            HopObservation(hop="traffic", status="fail", detail="HTTP 503"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready backends"),
            HopObservation(hop="pods", status="ok"),
        ],
        pods=[PodInfo(name="api-1", phase="Running", ready=True)],
        platform=PlatformSnapshot(network_policy_count=1, network_policy_isolated=True),
    )
    scores, _ = score_all(snap)
    assert scores["network_policy_blocked"] >= 0.85
    d = diagnose(snap)
    assert d.root_cause == "network_policy_blocked"


def test_platform_causes_inactive_when_flag_off(monkeypatch):
    monkeypatch.setenv("DIAGNOSTIC_PLATFORM_CAUSES", "false")
    import importlib

    import app.config as cfg

    importlib.reload(cfg)
    snap = InvestigationSnapshot(
        namespace="ns",
        app="api",
        hops=[HopObservation(hop="traffic", status="fail", detail="HTTP 503")],
        pods=[PodInfo(name="api-1", phase="Running", ready=True)],
        platform=PlatformSnapshot(network_policy_count=1, network_policy_isolated=True),
    )
    scores, _ = score_all(snap)
    assert "network_policy_blocked" not in scores
    d = diagnose(snap)
    assert d.root_cause == "traffic_http_error"
