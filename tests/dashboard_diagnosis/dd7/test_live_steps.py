"""AD13 — progressive live step updates during agentic runs."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.agentic_diag.manager import _Job, agentic_diag_manager


def test_mid_run_steps_are_published(monkeypatch):
    import app.agentic_diag.manager as mgr

    seen = {"steps": 0}

    def _fake(ev):
        # By the time LLM is called, initial pack steps should already be published.
        seen["steps"] = len(job.steps or [])
        return {
            "root_cause": "inconclusive",
            "confidence": 0.4,
            "summary": "Ambiguous",
            "next_intent": "done",
            "next_reads": [],
            "proposed_command": "",
            "proposed_risk": "sensitive",
            "rationale": "stop",
        }

    monkeypatch.setattr(mgr, "reason_over_evidence", _fake)
    monkeypatch.setattr(mgr, "assess_sufficiency", lambda _p: None)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_REMEDIATION_PLAN", False)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_LIVE_MCP_READS", False)
    job = _Job(
        key="k-live",
        scan_id="s",
        namespace="ns",
        app="x",
        overall_status="fail",
        app_payload={
            "app": "x",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {"root_cause": "inconclusive", "operator_actions": []},
            "hops": [{"id": "probe", "status": "warn", "detail": "slow"}],
            "enrichment": {"rollout": {"desired": 1, "ready": 1}, "startup_triage": {"findings": []}},
        },
        shared_evidence={},
    )
    agentic_diag_manager._jobs[job.key] = job
    asyncio.run(agentic_diag_manager._simulate_diag(job))
    assert seen["steps"] >= 2
    assert len(job.steps or []) >= 2
    assert agentic_diag_manager._jobs[job.key].steps


def test_frontend_polls_running_and_needs_approval():
    html = Path("app/web/static/index.html").read_text(encoding="utf-8")
    assert 'st === "needs_approval"' in html
    assert "1500" in html
    assert "Step ${s.index}" in html
