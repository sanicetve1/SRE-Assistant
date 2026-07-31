"""RP3 — live MCP reads for remediation playbook steps."""

from __future__ import annotations

import asyncio

from app.agentic_diag.evidence_pack import build_evidence_pack
from app.agentic_diag.manager import _Job, agentic_diag_manager
from app.agentic_diag.mcp_reads import (
    map_step_to_tool,
    pick_pod_name,
    run_live_reads,
    summarize_tool_output,
)
from app.agentic_diag.playbooks import build_remediation_plan
from app.schemas.agentic_diag import RemediationStep
from app.tools.providers.ocp_mcp import OCPMCPProvider
from tests.phase07.fake_mcp import FAILING_POD, FakeMCPClient


def test_map_log_step_to_pods_log():
    step = RemediationStep(
        id="2",
        kind="read",
        title="Inspect recent container logs",
        command="oc logs -n ns -l app=x --tail=100 --previous",
    )
    tool, args = map_step_to_tool(step, namespace="ns", app="x", pod_name="x-abc")
    assert tool == "pods_log"
    assert args["name"] == "x-abc"
    assert args["namespace"] == "ns"


def test_map_mutate_returns_none():
    step = RemediationStep(
        id="6",
        kind="mutate",
        title="Recreate pod",
        command="oc delete pod -n ns -l app=x",
        requires_approval=True,
    )
    assert map_step_to_tool(step, namespace="ns", app="x", pod_name="x-1") is None


def test_pick_pod_name_prefers_app_match():
    pods = {
        "items": [
            {"metadata": {"name": "other-1"}},
            {"metadata": {"name": "sre-crashloop-xyz", "labels": {"app": "sre-crashloop"}}},
        ]
    }
    assert pick_pod_name(pods, "sre-crashloop") == "sre-crashloop-xyz"


def test_summarize_includes_waiting_reason():
    text = summarize_tool_output(FAILING_POD)
    assert "CrashLoopBackOff" in text


def test_run_live_reads_fills_results(monkeypatch):
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)
    pack = build_evidence_pack(
        {
            "app": "redis",
            "namespace": "app-backend",
            "overall_status": "fail",
            "diagnosis": {"root_cause": "crash_loop", "confidence": 0.9, "summary": "cl"},
            "hops": [],
            "enrichment": {},
        }
    )
    plan = build_remediation_plan(pack)
    fake = FakeMCPClient()
    provider = OCPMCPProvider(mcp_client=fake)

    async def _call(tool: str, args: dict):
        return await provider.call_tool(tool, args)

    updated, used = asyncio.run(
        run_live_reads(
            plan,
            namespace="app-backend",
            app="redis",
            used_calls=0,
            call_tool=_call,
        )
    )
    assert used >= 2
    read_steps = [s for s in updated.steps if s.kind in {"read", "verify"}]
    done = [s for s in read_steps if s.status == "done" and s.result]
    assert len(done) >= 2
    log_step = next(s for s in updated.steps if "log" in s.title.lower())
    assert log_step.result and "CrashLoop" in log_step.result
    mutate = next(s for s in updated.steps if s.kind == "mutate")
    assert mutate.status == "suggested"  # not executed
    assert any(t[0] in {"pods_log", "pods_list_in_namespace", "pods_list"} for t in fake.calls)


def test_manager_live_mcp_path(monkeypatch):
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_REMEDIATION_PLAN", True)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_LIVE_MCP_READS", True)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", 10)

    fake = FakeMCPClient()
    provider = OCPMCPProvider(mcp_client=fake)

    async def _call(tool: str, args: dict):
        return await provider.call_tool(tool, args)

    job = _Job(
        key="k-live",
        scan_id="s",
        namespace="app-backend",
        app="redis",
        overall_status="fail",
        app_payload={
            "app": "redis",
            "namespace": "app-backend",
            "overall_status": "fail",
            "diagnosis": {"root_cause": "crash_loop", "confidence": 0.9, "summary": "cl"},
            "hops": [],
            "enrichment": {},
        },
    )
    agentic_diag_manager._jobs[job.key] = job
    try:
        # Call complete path directly with injected call_tool.
        async def _step(title, detail, tool=None, status="done"):
            return None

        findings = asyncio.run(
            agentic_diag_manager._complete_with_remediation_plan(
                job,
                evidence=build_evidence_pack(job.app_payload or {}),
                steps=[],
                used=0,
                step_fn=_step,
                live_mcp=True,
                call_tool=_call,
            )
        )
        assert findings
        assert job.remediation_plan
        log_steps = [
            s
            for s in job.remediation_plan["steps"]
            if "log" in str(s.get("title") or "").lower()
        ]
        assert log_steps
        assert log_steps[0].get("result")
        assert "CrashLoop" in str(log_steps[0].get("result"))
        assert job.mcp_calls_used >= 2
        assert job.approval and "oc delete pod" in job.approval["command"]
    finally:
        agentic_diag_manager._jobs.pop(job.key, None)
