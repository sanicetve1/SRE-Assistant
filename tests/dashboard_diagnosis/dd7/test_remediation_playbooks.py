"""RP0–RP2 — remediation playbooks for crash_loop / image_pull / selector_mismatch."""

from __future__ import annotations

import asyncio

from app.agentic_diag.evidence_pack import build_evidence_pack
from app.agentic_diag.manager import _Job, agentic_diag_manager
from app.agentic_diag.playbooks import build_remediation_plan, first_mutate_step


def _pack(root: str, app: str = "demo") -> dict:
    return build_evidence_pack(
        {
            "app": app,
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {
                "root_cause": root,
                "confidence": 0.9,
                "summary": f"Engine says {root}",
                "operator_actions": [],
                "evidence": [{"fact": f"detected {root}"}],
            },
            "hops": [{"id": "pods", "status": "fail", "detail": "bad"}],
            "enrichment": {"startup_triage": {"findings": [], "log_snippets": []}},
        }
    )


def test_playbook_crash_loop_has_ordered_steps_and_mutate():
    plan = build_remediation_plan(_pack("crash_loop", "sre-crashloop"))
    assert plan.root_cause == "crash_loop"
    assert len(plan.steps) >= 6
    kinds = [s.kind for s in plan.steps]
    assert "read" in kinds
    assert "mutate" in kinds
    mutate = first_mutate_step(plan)
    assert mutate is not None
    assert mutate.requires_approval is True
    assert "oc delete pod" in (mutate.command or "")
    assert "sre-crashloop" in (mutate.command or "")


def test_playbook_image_pull_and_selector_mismatch():
    img = build_remediation_plan(_pack("image_pull", "sre-image-pull"))
    assert img.root_cause == "image_pull"
    assert first_mutate_step(img) is not None
    assert any("imagePull" in (s.title or "") or "pull" in (s.title or "").lower() for s in img.steps)

    sel = build_remediation_plan(_pack("selector_mismatch", "sre-selector-mismatch"))
    assert sel.root_cause == "selector_mismatch"
    assert any("selector" in (s.title or "").lower() for s in sel.steps)
    # Service-only fix: no delete-pod Approve gate.
    assert first_mutate_step(sel) is None


def test_oom_killed_reuses_crash_playbook():
    plan = build_remediation_plan(_pack("oom_killed"))
    assert any("memory" in s.title.lower() or "OOM" in s.title for s in plan.steps)
    assert any(s.kind == "mutate" for s in plan.steps)


def test_manager_attaches_remediation_plan_when_flag_on(monkeypatch):
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_REMEDIATION_PLAN", True)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_LIVE_MCP_READS", False)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)
    job = _Job(
        key="k-rp",
        scan_id="s",
        namespace="ns",
        app="sre-crashloop",
        overall_status="fail",
        app_payload={
            "app": "sre-crashloop",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {
                "root_cause": "crash_loop",
                "confidence": 0.91,
                "summary": "CrashLoopBackOff",
                "operator_actions": [],
            },
            "hops": [{"id": "pods", "status": "fail", "detail": "CrashLoop"}],
            "enrichment": {},
        },
    )
    agentic_diag_manager._jobs[job.key] = job
    try:
        findings = asyncio.run(agentic_diag_manager._simulate_diag(job))
        assert findings
        assert job.remediation_plan is not None
        assert job.remediation_plan["root_cause"] == "crash_loop"
        assert len(job.remediation_plan["steps"]) >= 6
        assert job.approval is not None
        assert job.approval["status"] == "pending"
        assert "oc delete pod" in job.approval["command"]
        assert job.status != "needs_approval"
    finally:
        agentic_diag_manager._jobs.pop(job.key, None)


def test_manager_approve_mutate_on_complete_status(monkeypatch):
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_REMEDIATION_PLAN", True)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_LIVE_MCP_READS", False)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_EXECUTE_APPROVED", False)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)
    job = _Job(
        key="k-rp-apr",
        scan_id="s",
        namespace="ns",
        app="sre-image-pull",
        overall_status="fail",
        status="running",
        app_payload={
            "app": "sre-image-pull",
            "namespace": "ns",
            "overall_status": "fail",
            "diagnosis": {"root_cause": "image_pull", "confidence": 0.88},
            "hops": [],
            "enrichment": {},
        },
    )
    agentic_diag_manager._jobs[job.key] = job
    try:
        asyncio.run(agentic_diag_manager._simulate_diag(job))
        job.status = "complete"
        assert job.approval and job.approval["status"] == "pending"
        ok = asyncio.run(agentic_diag_manager.apply_approval(job.key, "approve"))
        assert ok is True
        assert job.approval["status"] == "approved"
        mutate_steps = [
            s for s in (job.remediation_plan or {}).get("steps") or [] if s.get("requires_approval")
        ]
        assert mutate_steps
        assert mutate_steps[0]["status"] == "done"
    finally:
        agentic_diag_manager._jobs.pop(job.key, None)


def test_ui_renders_remediation_plan_markup():
    html = open("app/web/static/index.html", encoding="utf-8").read()
    assert "renderRemediationPlan" in html
    assert "Approve mutate" in html
    assert "remediation_plan" in html
