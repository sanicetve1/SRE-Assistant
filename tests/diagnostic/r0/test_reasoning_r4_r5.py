"""R4 deepen planner + R5 pod_crash_or_pull hardening."""

from __future__ import annotations

import pytest

from app.diagnostic.engine import diagnose
from app.diagnostic.reasoning.deepen import plan_deepen
from app.diagnostic.reasoning.findings import compile_findings
from app.diagnostic.reasoning.score import score_contracts
from app.diagnostic.reasoning.symptom import detect_symptom_family
from app.diagnostic.types import (
    EventInfo,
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


def test_deepen_prefers_pods_list_when_inventory_missing():
    snap = _snap(
        hops=[
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
        ],
        pods=[],
        workload=None,
    )
    findings = compile_findings(snap)
    scores = score_contracts(
        family="route_http_503", findings=findings, snapshot=snap
    )
    probe = plan_deepen(snap, findings=findings, scores=scores)
    assert probe is not None
    assert probe.tool == "pods_list"


def test_deepen_prefers_events_when_readiness_ambiguous():
    snap = _snap(
        hops=[
            HopObservation(hop="traffic", status="fail", detail="HTTP 503"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready, 2 not ready"),
            HopObservation(hop="pods", status="warn", detail="not ready"),
        ],
        pods=[PodInfo(name="pay-1", phase="Running", ready=False)],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=1, ready=0),
        events=[],
    )
    findings = compile_findings(snap)
    scores = score_contracts(
        family="route_http_503", findings=findings, snapshot=snap
    )
    probe = plan_deepen(
        snap,
        findings=findings,
        scores=scores,
        open_hypotheses=["readiness_failing", "rollout_stuck"],
    )
    assert probe is not None
    assert probe.tool == "events_list"


def test_family_prefers_crash_over_traffic_503():
    snap = _snap(
        hops=[
            HopObservation(hop="traffic", status="fail", detail="HTTP 503"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
            HopObservation(hop="pods", status="fail", detail="CrashLoopBackOff"),
        ],
        pods=[
            PodInfo(
                name="pay-1",
                phase="Running",
                ready=False,
                symptoms=["CrashLoopBackOff"],
            )
        ],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=1, ready=0),
    )
    assert detect_symptom_family(snap) == "pod_crash_or_pull"


def test_reason_crash_loop_wins_with_traffic_noise(reasoning_on):
    snap = _snap(
        hops=[
            HopObservation(hop="route", status="ok"),
            HopObservation(hop="traffic", status="fail", detail="HTTP 503"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
            HopObservation(hop="pods", status="fail", detail="CrashLoopBackOff"),
            HopObservation(hop="container", status="fail", detail="CrashLoopBackOff"),
        ],
        pods=[
            PodInfo(
                name="pay-1",
                phase="Running",
                ready=False,
                symptoms=["CrashLoopBackOff"],
            )
        ],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=1, ready=0),
    )
    d = diagnose(snap)
    assert d.root_cause == "crash_loop"
    assert d.symptom_family == "pod_crash_or_pull"
    assert d.reasoning_engine is True
    assert "readiness_failing" in d.ruled_out or d.root_cause == "crash_loop"


def test_reason_image_pull_pack(reasoning_on):
    snap = _snap(
        hops=[
            HopObservation(hop="traffic", status="fail", detail="HTTP 503"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
            HopObservation(hop="pods", status="fail", detail="ImagePullBackOff"),
        ],
        pods=[
            PodInfo(
                name="pay-1",
                phase="Pending",
                ready=False,
                symptoms=["ImagePullBackOff"],
            )
        ],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=1, ready=0),
    )
    d = diagnose(snap)
    assert d.root_cause == "image_pull"
    assert d.symptom_family == "pod_crash_or_pull"
    assert d.reasoning_engine is True


def test_reason_config_still_wins_when_pending(reasoning_on):
    snap = _snap(
        hops=[
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
            HopObservation(hop="pods", status="fail", detail="Pending"),
            HopObservation(hop="container", status="fail", detail="CreateContainerConfigError"),
        ],
        pods=[
            PodInfo(
                name="pay-1",
                phase="Pending",
                ready=False,
                symptoms=["CreateContainerConfigError"],
            )
        ],
        workload=WorkloadInfo(kind="Deployment", name="pay", desired=1, ready=0),
        events=[
            EventInfo(
                reason="Failed",
                message="couldn't find key DATABASE_URL in ConfigMap demo/pay",
                type="Warning",
            )
        ],
    )
    d = diagnose(snap)
    assert d.root_cause == "config_key_missing"
    assert d.symptom_family == "pod_crash_or_pull"
