"""AD11 — rich evidence pack for agentic reasoner."""

from __future__ import annotations

from app.agentic_diag.evidence_pack import build_evidence_pack


def test_evidence_pack_includes_diagnosis_and_rollout():
    pack = build_evidence_pack(
        {
            "app": "flow-broken",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {
                "root_cause": "scaled_to_zero",
                "confidence": 0.9,
                "status": "complete",
                "operator_actions": [
                    {"action": "scale", "command": "oc scale deploy/flow-broken -n ns --replicas=1", "risk": "write"}
                ],
                "evidence": [{"ref": "rollout", "fact": "desired=0"}],
            },
            "hops": [
                {"id": "route", "label": "Route", "status": "pass", "detail": "ok", "evidence": ["host present"]},
                {"id": "pods", "label": "Pods", "status": "fail", "detail": "No matching pods"},
            ],
            "enrichment": {
                "rollout": {"kind": "Deployment", "desired": 0, "ready": 0, "updated": 0, "available": 0},
                "startup_triage": {
                    "top_reason": "no_pods",
                    "findings": [{"code": "no_pods", "title": "No pods", "summary": "No matching pods", "confidence": 0.8}],
                    "log_snippets": [],
                },
                "events": [{"type": "Warning", "reason": "FailedCreate", "message": "quota exceeded"}],
                "pods": [],
            },
        },
        shared={"failed_apps": 1},
    )
    assert pack["diagnosis"]["root_cause"] == "scaled_to_zero"
    assert pack["diagnosis"]["operator_actions"]
    assert pack["rollout"]["desired"] == 0
    assert pack["failing_hops"][0]["id"] == "pods"
    assert pack["pass_hops"][0]["id"] == "route"
    assert pack["warning_events"]
    assert isinstance(pack["gaps"], list)


def test_evidence_pack_gaps_when_diagnosis_missing():
    pack = build_evidence_pack(
        {
            "app": "a",
            "namespace": "n",
            "overall_status": "fail",
            "hops": [{"id": "pods", "status": "fail", "detail": "No matching pods"}],
            "enrichment": {},
        }
    )
    assert "diagnosis.root_cause missing" in pack["gaps"]
    assert "enrichment.rollout missing" in pack["gaps"]
    assert pack["failing_hops"]
