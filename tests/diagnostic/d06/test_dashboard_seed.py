"""D06 — dashboard seed mapping."""

from __future__ import annotations

from app.diagnostic.snapshot import snapshot_from_app_flow
from app.diagnostic.engine import diagnose
from app.diagnostic.walker import first_active_hop


def test_from_app_flow_maps_hops_and_sts():
    report = {
        "app": "flow-degraded",
        "namespace": "sanicetve1-dev",
        "workload_kind": "StatefulSet",
        "hops": [
            {"id": "route", "label": "Route", "status": "pass", "detail": "ok"},
            {"id": "service", "label": "Service", "status": "pass", "detail": "ok"},
            {
                "id": "endpoints",
                "label": "Endpoints",
                "status": "fail",
                "detail": "0 ready",
            },
            {"id": "pods", "label": "Pods", "status": "fail", "detail": "none"},
        ],
        "change_context": {
            "workload_kind": "StatefulSet",
            "replicas_desired": 0,
            "replicas_ready": 0,
        },
        "pod_names": [],
    }
    snap = snapshot_from_app_flow(report)
    assert snap is not None
    assert snap.app == "flow-degraded"
    hop, status = first_active_hop(snap)
    assert hop == "endpoints"
    assert status == "fail"
    d = diagnose(snap)
    assert d.root_cause == "scaled_to_zero"
    assert any("sts/" in a.command for a in d.operator_actions)


def test_prose_workload_still_works():
    from app.diagnostic.snapshot import build_snapshot_from_state
    from app.agent.state import create_initial_state
    import app.config as cfg

    # force engine on for builder
    old = cfg.DIAGNOSTIC_ENGINE_MODE
    cfg.DIAGNOSTIC_ENGINE_MODE = "shadow"
    cfg.FACT_EXTRACTOR_PROFILE = "ocp"
    cfg.TOOL_PROVIDERS = ["ocp-mcp"]
    try:
        state = create_initial_state()
        state["current_question"] = (
            "Investigate ONLY app 'web' in namespace 'app-backend'. "
            "Workload context: Deployment 0/0 ready. "
            "Dashboard failing hops: Endpoints=fail."
        )
        snap = build_snapshot_from_state(state)
        assert snap is not None
        assert snap.workload is not None
        assert snap.workload.kind == "Deployment"
        assert snap.workload.desired == 0
    finally:
        cfg.DIAGNOSTIC_ENGINE_MODE = old
