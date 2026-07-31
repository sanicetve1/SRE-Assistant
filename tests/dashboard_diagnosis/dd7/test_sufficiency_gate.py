"""AD12 — deterministic sufficiency gate."""

from __future__ import annotations

import asyncio

from app.agentic_diag.evidence_pack import build_evidence_pack
from app.agentic_diag.manager import _Job, agentic_diag_manager
from app.agentic_diag.sufficiency import assess_sufficiency


def test_sufficiency_scaled_to_zero_proposes_scale():
    pack = build_evidence_pack(
        {
            "app": "flow-broken",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {"root_cause": "scaled_to_zero", "confidence": 0.9, "operator_actions": []},
            "hops": [{"id": "pods", "status": "fail", "detail": "No matching pods"}],
            "enrichment": {"rollout": {"desired": 0, "ready": 0}, "startup_triage": {"findings": []}},
        }
    )
    gate = assess_sufficiency(pack)
    assert gate is not None
    assert gate["sufficient"] is True
    assert "oc scale" in gate["command"]
    assert gate["risk"] == "write"


def test_sufficiency_prefers_operator_action_command():
    pack = build_evidence_pack(
        {
            "app": "x",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {
                "root_cause": "no_pods",
                "operator_actions": [
                    {
                        "action": "scale",
                        "command": "oc scale deploy/x -n ns --replicas=2",
                        "risk": "write",
                        "reason": "replicas are 0",
                    }
                ],
            },
            "hops": [],
            "enrichment": {},
        }
    )
    gate = assess_sufficiency(pack)
    assert gate is not None
    assert gate["command"] == "oc scale deploy/x -n ns --replicas=2"
    assert gate["source"] == "diagnosis.operator_actions"


def test_manager_sufficiency_enters_needs_approval_without_llm(monkeypatch):
    import app.agentic_diag.manager as mgr

    called = {"n": 0}

    def _boom(_e):
        called["n"] += 1
        raise AssertionError("LLM should not be required for clear sufficiency cases")

    monkeypatch.setattr(mgr, "reason_over_evidence", _boom)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_REMEDIATION_PLAN", False)
    job = _Job(
        key="k-suf",
        scan_id="s",
        namespace="ns",
        app="flow-broken",
        overall_status="fail",
        app_payload={
            "app": "flow-broken",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {"root_cause": "scaled_to_zero", "operator_actions": []},
            "hops": [{"id": "pods", "status": "fail", "detail": "No matching pods"}],
            "enrichment": {"rollout": {"desired": 0, "ready": 0}, "startup_triage": {"findings": []}},
        },
        shared_evidence={},
    )
    out = asyncio.run(agentic_diag_manager._simulate_diag(job))
    assert out == []
    assert job.status == "needs_approval"
    assert job.approval and "oc scale" in (job.approval.get("command") or "")
    assert called["n"] == 0


def test_sufficiency_inconclusive_returns_none():
    pack = build_evidence_pack(
        {
            "app": "x",
            "namespace": "ns",
            "overall_status": "warn",
            "diagnosis": {"root_cause": "inconclusive", "status": "inconclusive", "operator_actions": []},
            "hops": [{"id": "probe", "status": "warn", "detail": "slow"}],
            "enrichment": {"rollout": {"desired": 2, "ready": 2}, "startup_triage": {"findings": []}},
        }
    )
    assert assess_sufficiency(pack) is None
