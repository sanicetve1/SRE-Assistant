"""Phase 9A — core failure detectors (selector, route, ports, OOM, exits)."""

from __future__ import annotations

from app.diagnostic import diagnose
from app.diagnostic.detectors import (
    analyze_port_alignment,
    analyze_route_admission,
    analyze_selector_match,
    extract_container_terminations,
)
from app.diagnostic.snapshot import build_scan_snapshot
from app.diagnostic.types import (
    HopObservation,
    InvestigationSnapshot,
    PodInfo,
    WorkloadInfo,
)
from app.scanner.app_flows import _hop_route


def test_9a1_selector_mismatch_vs_workload_labels():
    service = {"spec": {"selector": {"app": "payments"}}}
    workload = {
        "spec": {
            "replicas": 2,
            "template": {"metadata": {"labels": {"app": "payment"}}},
        }
    }
    pods = [
        {
            "metadata": {"name": "payment-1", "labels": {"app": "payment"}},
            "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]},
        }
    ]
    analysis = analyze_selector_match(service, pods, workload)
    assert analysis["selector_mismatch"] is True
    assert analysis["selector_matched_count"] == 0

    snap = InvestigationSnapshot(
        namespace="ns",
        app="payments",
        hops=[
            HopObservation(hop="service", status="ok"),
            HopObservation(hop="endpoints", status="fail", detail="0 ready"),
        ],
        workload=WorkloadInfo(kind="Deployment", name="payments", desired=2, ready=0),
        pods=[],
        resources=analysis,
    )
    d = diagnose(snap)
    assert d.root_cause == "selector_mismatch"
    assert d.confidence >= 0.9
    assert any("selector" in a.command or "get svc" in a.command for a in d.operator_actions)


def test_9a1_scaled_zero_not_selector_mismatch():
    service = {"spec": {"selector": {"app": "web"}}}
    workload = {
        "spec": {
            "replicas": 0,
            "template": {"metadata": {"labels": {"app": "web"}}},
        }
    }
    analysis = analyze_selector_match(service, [], workload)
    assert analysis["selector_mismatch"] is False


def test_9a2_route_not_admitted_reason():
    route = {
        "metadata": {"name": "web"},
        "spec": {"host": "web.apps.example.com"},
        "status": {
            "ingress": [
                {
                    "conditions": [
                        {
                            "type": "Admitted",
                            "status": "False",
                            "reason": "HostAlreadyClaimed",
                            "message": "route host already claimed by other-route",
                        }
                    ]
                }
            ]
        },
    }
    admission = analyze_route_admission(route)
    assert admission["route_admitted"] is False
    assert admission["route_admission_reason"] == "HostAlreadyClaimed"

    hop = _hop_route(route, "web")
    assert hop.status == "warn"
    assert "HostAlreadyClaimed" in hop.detail

    snap = InvestigationSnapshot(
        namespace="ns",
        app="web",
        hops=[HopObservation(hop="route", status="warn", detail=hop.detail)],
        resources=admission,
    )
    d = diagnose(snap)
    assert d.root_cause == "route_not_admitted"
    assert d.confidence >= 0.9


def test_9a3_port_mismatch():
    service = {
        "spec": {
            "selector": {"app": "web"},
            "ports": [{"port": 80, "targetPort": 8080}],
        }
    }
    pods = [
        {
            "metadata": {"name": "web-1", "labels": {"app": "web"}},
            "spec": {
                "containers": [
                    {"name": "app", "ports": [{"containerPort": 8443, "name": "https"}]}
                ]
            },
            "status": {"phase": "Running"},
        }
    ]
    analysis = analyze_port_alignment(service, pods)
    assert analysis["port_mismatch"] is True

    snap = InvestigationSnapshot(
        namespace="ns",
        app="web",
        hops=[
            HopObservation(hop="service", status="ok"),
            HopObservation(hop="endpoints", status="warn", detail="ready"),
            HopObservation(hop="traffic", status="fail", detail="connection refused"),
        ],
        pods=[PodInfo(name="web-1", phase="Running", ready=True)],
        resources=analysis,
    )
    d = diagnose(snap)
    assert d.root_cause == "port_mismatch"


def test_9a4_oom_from_exit_137():
    pod = {
        "metadata": {"name": "web-1"},
        "status": {
            "phase": "Running",
            "containerStatuses": [
                {
                    "name": "app",
                    "state": {"waiting": {"reason": "CrashLoopBackOff"}},
                    "lastState": {
                        "terminated": {"exitCode": 137, "reason": "OOMKilled"}
                    },
                }
            ],
        },
    }
    rows = extract_container_terminations([pod])
    assert any(r["exit_code"] == 137 for r in rows)

    snap = build_scan_snapshot(
        namespace="ns",
        app="web",
        hops=[{"id": "pods", "status": "fail", "detail": "CrashLoop"}],
        pods=[pod],
    )
    assert "OOMKilled" in snap.pods[0].symptoms
    assert snap.pods[0].last_exit_code == 137
    d = diagnose(snap)
    assert d.root_cause == "oom_killed"
    assert d.confidence >= 0.9


def test_9a5_non_oom_exit_supports_crash_loop():
    snap = InvestigationSnapshot(
        namespace="ns",
        app="web",
        hops=[HopObservation(hop="pods", status="fail", detail="crash")],
        pods=[
            PodInfo(
                name="web-1",
                phase="Running",
                ready=False,
                symptoms=["CrashLoopBackOff"],
                last_exit_code=1,
                last_termination_reason="Error",
            )
        ],
    )
    d = diagnose(snap)
    assert d.root_cause == "crash_loop"
