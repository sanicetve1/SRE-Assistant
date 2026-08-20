"""SA1 What-changed — RS previous image + scan-over-scan delta."""

from __future__ import annotations

from app.scanner.change_context import build_change_context
from app.scanner.change_memory import (
    clear,
    fingerprint_app,
    get_previous,
    remember_app,
)


def test_replica_set_previous_image():
    deploy = {
        "metadata": {"name": "pay", "uid": "deploy-uid", "generation": 2},
        "spec": {
            "replicas": 1,
            "template": {"spec": {"containers": [{"image": "quay.io/demo/app:v2"}]}},
        },
        "status": {"readyReplicas": 0, "observedGeneration": 2},
    }
    replica_sets = [
        {
            "metadata": {
                "name": "pay-bbb",
                "uid": "rs2",
                "creationTimestamp": "2026-08-03T12:00:00Z",
                "ownerReferences": [{"kind": "Deployment", "name": "pay", "uid": "deploy-uid"}],
            },
            "spec": {
                "template": {"spec": {"containers": [{"image": "quay.io/demo/app:v2"}]}}
            },
        },
        {
            "metadata": {
                "name": "pay-aaa",
                "uid": "rs1",
                "creationTimestamp": "2026-08-01T12:00:00Z",
                "ownerReferences": [{"kind": "Deployment", "name": "pay", "uid": "deploy-uid"}],
            },
            "spec": {
                "template": {"spec": {"containers": [{"image": "quay.io/demo/app:v1"}]}}
            },
        },
    ]
    ctx = build_change_context(
        workload_kind="Deployment",
        workload=deploy,
        pods=[
            {
                "metadata": {"creationTimestamp": "2026-08-03T12:05:00Z"},
                "status": {
                    "phase": "Running",
                    "conditions": [
                        {
                            "type": "Ready",
                            "status": "False",
                            "lastTransitionTime": "2026-08-03T12:05:00Z",
                        }
                    ],
                    "containerStatuses": [{"ready": False, "state": {"waiting": {"reason": "CrashLoopBackOff"}}}],
                },
            }
        ],
        events=[],
        app_failing=True,
        replica_sets=replica_sets,
    )
    assert ctx is not None
    assert ctx.image_changed is True
    assert ctx.previous_image == "quay.io/demo/app:v1"
    assert ctx.image == "quay.io/demo/app:v2"
    assert any("Image:" in line and "v1" in line and "v2" in line for line in ctx.change_lines)
    assert ctx.failing_since


def test_scan_delta_status_and_replicas():
    clear()
    remember_app(
        "demo",
        "pay",
        {
            "overall_status": "pass",
            "root_cause": "healthy",
            "image": "quay.io/demo/app:v1",
            "replicas_desired": 2,
            "replicas_ready": 2,
        },
    )
    prev = get_previous("demo", "pay")
    assert prev and prev["overall_status"] == "pass"

    ctx = build_change_context(
        workload_kind="Deployment",
        workload={
            "metadata": {"name": "pay", "generation": 3},
            "spec": {
                "replicas": 0,
                "template": {"spec": {"containers": [{"image": "quay.io/demo/app:v1"}]}},
            },
            "status": {"readyReplicas": 0},
        },
        pods=[],
        events=[],
        app_failing=True,
        previous_scan=prev,
    )
    assert ctx is not None
    assert ctx.previous_overall_status == "pass"
    assert ctx.previous_replicas_desired == 2
    assert ctx.replicas_desired == 0
    assert any("Replicas desired: 2 → 0" in line for line in ctx.change_lines)
    from app.scanner.change_context import apply_diagnosis_change_delta

    ctx2 = apply_diagnosis_change_delta(
        ctx,
        previous_scan=prev,
        diagnosis={"root_cause": "scaled_to_zero"},
        overall_status="fail",
    )
    assert ctx2 is not None
    assert any("healthy" in line.lower() or "Status:" in line for line in ctx2.change_lines)
    assert ctx2.previous_root_cause == "healthy"


def test_fingerprint_app():
    fp = fingerprint_app(
        {
            "overall_status": "fail",
            "diagnosis": {"root_cause": "crash_loop"},
            "change_context": {"image": "x:1", "replicas_desired": 1, "replicas_ready": 0},
        }
    )
    assert fp["root_cause"] == "crash_loop"
    assert fp["image"] == "x:1"
