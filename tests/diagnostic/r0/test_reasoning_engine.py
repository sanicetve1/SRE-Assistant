"""R0–R2 reasoning engine — findings, contracts, diagnose(on)."""

from __future__ import annotations

import pytest

from app.diagnostic.engine import diagnose
from app.diagnostic.reasoning.findings import compile_findings
from app.diagnostic.reasoning.symptom import detect_symptom_family
from app.diagnostic.types import (
    HopObservation,
    InvestigationSnapshot,
    PodInfo,
    WorkloadInfo,
)


@pytest.fixture
def reasoning_on(monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "on")
    yield


def _snap(**kwargs) -> InvestigationSnapshot:
    base = dict(
        namespace="demo",
        app="pay",
        hops=[],
        pods=[],
        events=[],
        resources={},
    )
    base.update(kwargs)
    return InvestigationSnapshot(**base)


def test_compile_findings_scaled_to_zero():
    snap = _snap(
        hops=[
            HopObservation(hop="route", status="ok"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
        ],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=0, ready=0),
    )
    findings = compile_findings(snap)
    assert findings.has("F_SCALED_TO_ZERO")
    assert findings.has("F_ENDPOINTS_READY_ZERO")
    assert findings.has("F_NO_PODS")


def test_symptom_family_traffic_503():
    snap = _snap(
        hops=[
            HopObservation(hop="route", status="ok"),
            HopObservation(hop="traffic", status="fail", detail="HTTP 503"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready, 2 not ready"),
        ],
        pods=[PodInfo(name="pay-1", phase="Running", ready=False)],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=1, ready=0),
    )
    assert detect_symptom_family(snap) == "route_http_503"


def test_reason_readiness_failing(reasoning_on):
    snap = _snap(
        hops=[
            HopObservation(hop="route", status="ok"),
            HopObservation(hop="traffic", status="fail", detail="HTTP 503"),
            HopObservation(hop="service", status="ok"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready, 3 not ready"),
            HopObservation(hop="pods", status="warn", detail="Running not ready"),
        ],
        pods=[PodInfo(name="pay-1", phase="Running", ready=False)],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=1, ready=0),
        events=[],
    )
    d = diagnose(snap)
    assert d.reasoning_engine is True
    assert d.symptom_family == "route_http_503"
    assert d.root_cause == "readiness_failing"
    assert d.status == "complete"
    assert d.confidence >= 0.85
    assert "F_PODS_RUNNING_NOT_READY" in d.findings
    assert d.hypothesis_scores


def test_reason_scaled_to_zero(reasoning_on):
    snap = _snap(
        hops=[
            HopObservation(hop="route", status="ok"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
            HopObservation(hop="pods", status="fail", detail="no pods"),
        ],
        pods=[],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=0, ready=0),
    )
    d = diagnose(snap)
    assert d.root_cause == "scaled_to_zero"
    assert d.status == "complete"
    assert "readiness_failing" in d.ruled_out or d.confidence >= 0.85


def test_reason_selector_mismatch(reasoning_on):
    snap = _snap(
        hops=[
            HopObservation(hop="route", status="ok"),
            HopObservation(hop="endpoints", status="fail", detail="selector mismatch"),
        ],
        pods=[],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=2, ready=2),
        resources={
            "selector_mismatch": True,
            "selector_mismatch_detail": "Service selector app=pay matches 0 pods",
        },
    )
    d = diagnose(snap)
    assert d.root_cause == "selector_mismatch"
    assert d.status == "complete"


def test_reason_route_not_admitted(reasoning_on):
    snap = _snap(
        hops=[
            HopObservation(hop="route", status="fail", detail="Route not admitted"),
            HopObservation(hop="endpoints", status="ok"),
        ],
        pods=[PodInfo(name="pay-1", phase="Running", ready=True)],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=1, ready=1),
        resources={"route_admitted": False, "route_admission_reason": "HostAlreadyClaimed"},
    )
    d = diagnose(snap)
    assert d.root_cause == "route_not_admitted"
    assert d.status == "complete"


def test_legacy_unchanged_when_reasoning_off(monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")
    snap = _snap(
        hops=[
            HopObservation(hop="route", status="ok"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
        ],
        pods=[],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=0, ready=0),
    )
    d = diagnose(snap)
    assert d.reasoning_engine is False
    assert d.root_cause == "scaled_to_zero"
    assert d.symptom_family is None
