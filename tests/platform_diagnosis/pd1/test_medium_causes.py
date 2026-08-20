"""PD1 — medium causes (rollout_stuck + strengthened Tier-1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.diagnostic import diagnose
from app.diagnostic.types import HopObservation, InvestigationSnapshot, PodInfo, WorkloadInfo

FIXTURES = Path(__file__).resolve().parent.parent.parent / "diagnostic" / "fixtures"


@pytest.fixture(autouse=True)
def enable_platform_causes(monkeypatch):
    # setattr (not reload): reload re-reads .env and can re-enable the reasoner.
    monkeypatch.setenv("DIAGNOSTIC_PLATFORM_CAUSES", "true")
    monkeypatch.setattr("app.config.DIAGNOSTIC_PLATFORM_CAUSES", True)
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")


def _load(name: str) -> InvestigationSnapshot:
    return InvestigationSnapshot.model_validate(
        json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    )


def test_rollout_stuck_fixture():
    snap = _load("pd-rollout-stuck")
    d = diagnose(snap)
    assert d.root_cause == "rollout_stuck"
    assert d.status == "complete"
    assert d.confidence >= 0.85


def test_traffic_http_503_scores_high():
    snap = InvestigationSnapshot(
        namespace="ns",
        app="api",
        hops=[
            HopObservation(hop="traffic", status="fail", detail="HTTP 503 service unavailable"),
            HopObservation(hop="pods", status="ok"),
        ],
        pods=[PodInfo(name="api-1", phase="Running", ready=True)],
    )
    d = diagnose(snap)
    assert d.root_cause == "traffic_http_error"
    assert d.confidence >= 0.85


def test_readiness_from_container_hop():
    snap = InvestigationSnapshot(
        namespace="ns",
        app="api",
        hops=[
            HopObservation(hop="endpoints", status="fail"),
            HopObservation(hop="container", status="fail", detail="Readiness probe failed"),
        ],
        pods=[PodInfo(name="api-1", phase="Running", ready=False)],
    )
    d = diagnose(snap)
    assert d.root_cause == "readiness_failing"
    assert d.confidence >= 0.85
