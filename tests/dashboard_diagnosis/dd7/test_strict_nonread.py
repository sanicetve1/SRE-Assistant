"""AD14 — strict non-read upgrade + targeted reads."""

from __future__ import annotations

import asyncio

from app.agentic_diag.evidence_pack import build_evidence_pack
from app.agentic_diag.manager import _Job, agentic_diag_manager
from app.agentic_diag.sufficiency import select_targeted_reads, upgrade_llm_if_advisory


def test_upgrade_advisory_to_scale_command():
    pack = build_evidence_pack(
        {
            "app": "flow-broken",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {"root_cause": "no_pods", "operator_actions": []},
            "hops": [{"id": "pods", "status": "fail", "detail": "No matching pods"}],
            "enrichment": {"rollout": {"desired": 0}, "startup_triage": {"findings": []}},
        }
    )
    llm = {
        "root_cause": "No pods created for this app",
        "confidence": 0.7,
        "summary": "No pods",
        "next_intent": "done",
        "next_reads": [],
        "proposed_command": "",
        "proposed_risk": "sensitive",
        "rationale": "Check Deployment/StatefulSet replicas and selectors.",
    }
    upgraded = upgrade_llm_if_advisory(pack, llm)
    assert upgraded["next_intent"] == "non_read_action"
    assert "oc scale" in upgraded["proposed_command"]


def test_select_targeted_reads_skips_redundant_pack_tools():
    tools = select_targeted_reads(
        ["pods_list", "resources_list"],
        already_used={"pods_list", "events_list", "resources_list", "pods_log"},
        gaps=["enrichment.rollout missing"],
        limit=2,
    )
    assert "pods_list" not in tools
    assert "pods_get" in tools


def test_manager_upgrades_advisory_llm_to_needs_approval(monkeypatch):
    import app.agentic_diag.manager as mgr

    monkeypatch.setattr(mgr, "assess_sufficiency", lambda _p: None)
    monkeypatch.setattr(
        mgr,
        "reason_over_evidence",
        lambda _e: {
            "root_cause": "No pods created for this app",
            "confidence": 0.7,
            "summary": "No pods",
            "next_intent": "done",
            "next_reads": [],
            "proposed_command": "",
            "proposed_risk": "sensitive",
            "rationale": "Check Deployment/StatefulSet replicas and selectors.",
        },
    )
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_REMEDIATION_PLAN", False)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_LIVE_MCP_READS", False)
    job = _Job(
        key="k-up",
        scan_id="s",
        namespace="ns",
        app="flow-broken",
        overall_status="fail",
        app_payload={
            "app": "flow-broken",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {"root_cause": "no_pods", "operator_actions": []},
            "hops": [{"id": "pods", "status": "fail", "detail": "No matching pods"}],
            "enrichment": {"rollout": {"desired": 0}, "startup_triage": {"findings": []}},
        },
        shared_evidence={},
    )
    out = asyncio.run(agentic_diag_manager._simulate_diag(job))
    assert out == []
    assert job.status == "needs_approval"
    assert "oc scale" in (job.approval or {}).get("command", "")
