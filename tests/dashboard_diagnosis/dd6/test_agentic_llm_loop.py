"""P2/P3/P4/P5/P6 LLM-guided agentic loop tests."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from app.agentic_diag.manager import _Job, agentic_diag_manager
from app.agentic_diag.llm_reasoner import reason_over_evidence


def test_llm_reasoner_fallback_shape():
    out = reason_over_evidence(
        {
            "app": {"name": "x", "namespace": "n"},
            "failing_hops": [{"id": "pods", "detail": "No matching pods"}],
            "startup_triage": {"findings": []},
        }
    )
    assert "root_cause" in out
    assert "confidence" in out
    assert out["next_intent"] in {"done", "needs_more_evidence", "non_read_action"}


def test_manager_needs_approval_for_non_read(monkeypatch):
    import app.agentic_diag.manager as mgr

    monkeypatch.setattr(
        mgr,
        "reason_over_evidence",
        lambda _e: {
            "root_cause": "no_pods",
            "confidence": 0.9,
            "summary": "No pods created",
            "next_intent": "non_read_action",
            "next_reads": [],
            "proposed_command": "oc scale deploy/flow-broken -n ns --replicas=1",
            "proposed_risk": "write",
            "rationale": "Scale up deployment",
        },
    )
    job = _Job(
        key="k",
        scan_id="s",
        namespace="ns",
        app="flow-broken",
        overall_status="fail",
        app_payload={"hops": [{"id": "pods", "status": "fail", "detail": "No matching pods"}], "enrichment": {}},
        shared_evidence={},
    )
    out = asyncio.run(agentic_diag_manager._simulate_diag(job))
    assert out == []
    assert job.status == "needs_approval"
    assert job.approval is not None
    assert job.approval.get("impact_hint")
    assert job.approval.get("risk") == "write"
    assert any("Based on" in (s.get("detail") or "") for s in (job.steps or []))


def test_needs_more_evidence_replan_loop(monkeypatch):
    import app.agentic_diag.manager as mgr

    calls = {"n": 0}

    def _fake(ev):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "root_cause": "uncertain",
                "confidence": 0.4,
                "summary": "Need more evidence",
                "next_intent": "needs_more_evidence",
                "next_reads": ["pods_get", "routes_list"],
                "proposed_command": "",
                "proposed_risk": "sensitive",
                "rationale": "Uncertainty high",
            }
        return {
            "root_cause": "scaled_to_zero",
            "confidence": 0.86,
            "summary": "Replicas set to 0",
            "next_intent": "done",
            "next_reads": [],
            "proposed_command": "",
            "proposed_risk": "sensitive",
            "rationale": "Confirmed after extra reads",
        }

    monkeypatch.setattr(mgr, "reason_over_evidence", _fake)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)
    job = _Job(
        key="k-replan",
        scan_id="s",
        namespace="ns",
        app="flow-broken",
        overall_status="fail",
        app_payload={"hops": [{"id": "pods", "status": "fail", "detail": "scaled"}], "enrichment": {}},
        shared_evidence={},
    )
    findings = asyncio.run(agentic_diag_manager._simulate_diag(job))
    assert calls["n"] == 2
    assert any("Additional read check" in (s.get("title") or "") for s in (job.steps or []))
    assert any("Based on Step" in (s.get("detail") or "") for s in (job.steps or []))
    assert any("Likely cause: scaled_to_zero" in (f.get("title") or "") for f in findings)


def test_replan_budget_stops_extra_reads(monkeypatch):
    import app.agentic_diag.manager as mgr

    monkeypatch.setattr(
        mgr,
        "reason_over_evidence",
        lambda _e: {
            "root_cause": "uncertain",
            "confidence": 0.3,
            "summary": "Need more",
            "next_intent": "needs_more_evidence",
            "next_reads": ["pods_get", "routes_list"],
            "proposed_command": "",
            "proposed_risk": "sensitive",
            "rationale": "need more",
        },
    )
    # Initial pack uses 4 calls; next additional read should exhaust budget.
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 4)
    job = _Job(
        key="k-budget",
        scan_id="s",
        namespace="ns",
        app="a",
        overall_status="fail",
        app_payload={"hops": [], "enrichment": {}},
    )
    with pytest.raises(RuntimeError, match="budget"):
        asyncio.run(agentic_diag_manager._simulate_diag(job))


def test_reject_replans_with_read_only(monkeypatch):
    import app.agentic_diag.manager as mgr

    calls = {"n": 0}

    def _fake_reason(_e):
        calls["n"] += 1
        return {
            "root_cause": "read_only_path",
            "confidence": 0.7,
            "summary": "Use existing evidence without writes",
            "next_intent": "done",
            "next_reads": [],
            "proposed_command": "",
            "proposed_risk": "sensitive",
            "rationale": "Replanned from read evidence",
        }

    monkeypatch.setattr(mgr, "reason_over_evidence", _fake_reason)
    job = _Job(
        key="k2",
        scan_id="s2",
        namespace="ns",
        app="flow-broken",
        overall_status="fail",
        approval={
            "request_id": "apr-1",
            "command": "oc scale deploy/flow-broken -n ns --replicas=1",
            "reason": "scale",
            "risk": "write",
            "status": "pending",
        },
        status="needs_approval",
        app_payload={"hops": [], "enrichment": {}},
        steps=[],
    )
    agentic_diag_manager._jobs[job.key] = job
    ok = asyncio.run(agentic_diag_manager.apply_approval(job.key, "reject"))
    assert ok is True
    assert job.status == "complete"
    assert job.findings
    assert calls["n"] >= 1
    assert any("replan" in (s.get("title") or "").lower() for s in (job.steps or []))


def test_audit_records_approve_and_reject(tmp_path, monkeypatch):
    audit_path = tmp_path / "agentic_approvals.log"
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_AUDIT_LOG_PATH", str(audit_path))

    job = _Job(
        key="k-audit",
        scan_id="s",
        namespace="ns",
        app="flow-broken",
        overall_status="fail",
        status="needs_approval",
        approval={
            "request_id": "apr-x",
            "command": "oc delete pod x -n ns",
            "reason": "force recreate",
            "risk": "delete",
            "status": "pending",
        },
        findings=[{"title": "Likely cause: crashloop", "summary": "x"}],
        app_payload={"hops": [], "enrichment": {}},
    )
    agentic_diag_manager._jobs[job.key] = job
    ok = asyncio.run(agentic_diag_manager.apply_approval(job.key, "approve"))
    assert ok is True
    lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["decision"] == "approve"
    assert rec["namespace"] == "ns"
    assert rec["app"] == "flow-broken"
    assert rec["root_cause"] == "crashloop"
    assert rec["evidence_hash"]
    assert rec["command"]

    # malformed line tolerance
    with audit_path.open("a", encoding="utf-8") as fh:
        fh.write("not-json\n")
    items = agentic_diag_manager.read_audits(limit=10)
    assert any(i.get("decision") == "approve" for i in items)


def test_frontend_timeline_markers():
    html = Path("app/web/static/index.html").read_text(encoding="utf-8")
    assert "Step ${s.index}" in html
    assert "impact_hint" in html
    assert "agentic-approve-btn" in html
    assert "agentic-reject-btn" in html
