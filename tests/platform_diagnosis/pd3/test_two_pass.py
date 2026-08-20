"""PD3 — two-pass platform scoring when pods OK but traffic/endpoints fail."""

from __future__ import annotations

import pytest

from app.diagnostic import diagnose
from app.diagnostic.scorer import score_all
from app.diagnostic.types import HopObservation, InvestigationSnapshot, PlatformSnapshot, PodInfo


@pytest.fixture(autouse=True)
def enable_platform_causes(monkeypatch):
    # setattr (not reload): reload re-reads .env and can re-enable the reasoner.
    monkeypatch.setenv("DIAGNOSTIC_PLATFORM_CAUSES", "true")
    monkeypatch.setattr("app.config.DIAGNOSTIC_PLATFORM_CAUSES", True)
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")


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
    monkeypatch.setattr("app.config.DIAGNOSTIC_PLATFORM_CAUSES", False)
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")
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
