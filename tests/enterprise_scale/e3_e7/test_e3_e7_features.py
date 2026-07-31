"""E3–E7 enterprise scale features."""

from __future__ import annotations

import pytest

from app.agentic_diag.execute import execute_approved_command, parse_allowlisted_mutation
from app.agentic_diag.evidence_pack import build_evidence_pack
from app.scanner.change_context import build_change_context
from app.scanner.enrichment.startup_triage import _compact_log
from app.scanner.namespace_root_cause import evaluate_namespace_root_causes
from app.scanner.status_precision import apply_degraded_status
from app.schemas.app_resources import AppEnrichment, AppMetrics


def test_degraded_from_high_cpu():  # TC-E3-01
    enr = AppEnrichment(app_metrics=AppMetrics(cpu_pct=95.0, mem_pct=40.0))
    assert apply_degraded_status("pass", enrichment=enr) == "degraded"


def test_degraded_from_restarts():  # TC-E3-02
    pods = [
        {
            "status": {
                "containerStatuses": [
                    {"restartCount": 2},
                    {"restartCount": 2},
                ]
            }
        }
    ]
    assert apply_degraded_status("pass", matched_pods=pods) == "degraded"


def test_fail_not_downgraded():  # TC-E3-03
    enr = AppEnrichment(app_metrics=AppMetrics(cpu_pct=99.0))
    assert apply_degraded_status("fail", enrichment=enr) == "fail"


def test_ns_banner_on_quota_storm():  # TC-E4-01
    banners = evaluate_namespace_root_causes(
        namespace_platform=[
            {
                "namespace": "ns1",
                "resource_quotas": {
                    "items": [
                        {
                            "name": "compute-deploy",
                            "metrics": [{"key": "cpu", "label": "cpu", "pct": 100.0}],
                        }
                    ]
                },
                "capacity": {},
            }
        ],
        apps=[
            {"app": "a", "namespace": "ns1", "overall_status": "fail"},
            {"app": "b", "namespace": "ns1", "overall_status": "fail"},
        ],
    )
    assert len(banners) == 1
    assert banners[0]["affected_apps"] == 2
    assert "quota" in banners[0]["detail"]


def test_ns_banner_absent_without_pressure():  # TC-E4-02
    assert (
        evaluate_namespace_root_causes(
            namespace_platform=[{"namespace": "ns1", "resource_quotas": None, "capacity": {}}],
            apps=[{"app": "a", "namespace": "ns1", "overall_status": "fail"}],
        )
        == []
    )


def test_compact_log_keeps_stack():  # TC-E5-01
    text = "ok\ninfo started\nTraceback (most recent call last):\n  File app.py\nException: boom\n"
    out = _compact_log(text)
    assert "Exception" in out or "Traceback" in out


def test_evidence_pack_stack_snippets():  # TC-E5-02
    pack = build_evidence_pack(
        {
            "app": "x",
            "namespace": "ns",
            "overall_status": "fail",
            "hops": [],
            "diagnosis": {},
            "enrichment": {
                "startup_triage": {
                    "log_snippets": ["pod: Traceback (most recent) Exception: boom"],
                    "findings": [],
                },
                "events": [{"type": "Warning", "reason": "Failed", "message": "quota exceeded"}],
            },
        }
    )
    assert pack["startup_triage"]["stack_snippets"]
    assert pack["warning_events"]


def test_recent_change_image_diff():  # TC-E6-01
    ctx = build_change_context(
        workload_kind="Deployment",
        workload={
            "metadata": {
                "annotations": {
                    "ocp-agent.io/previous-image": "img:1",
                    "kubernetes.io/change-cause": "deploy",
                }
            },
            "spec": {"replicas": 1, "template": {"spec": {"containers": [{"image": "img:2"}]}}},
            "status": {"readyReplicas": 1},
        },
        pods=[],
        events=[],
        app_failing=True,
    )
    assert ctx is not None
    assert ctx.image_changed is True
    assert ctx.recent_change is True


def test_gitops_missing_silent():  # TC-E6-02
    ctx = build_change_context(
        workload_kind="Deployment",
        workload={
            "metadata": {"annotations": {}},
            "spec": {"replicas": 1, "template": {"spec": {"containers": [{"image": "img:1"}]}}},
            "status": {"readyReplicas": 1},
        },
        pods=[],
        events=[],
        app_failing=False,
    )
    assert ctx is not None
    assert ctx.gitops_source is None


def test_parse_scale_allowlist():  # TC-E7-03 helper
    assert parse_allowlisted_mutation("oc scale deploy/foo --replicas=3")["replicas"] == 3
    assert parse_allowlisted_mutation("oc get pods") is None


def test_execute_scale_on_fake():  # TC-E7-02
    from tests.phase12.fake_cluster import FakeClusterClient, NS

    client = FakeClusterClient(
        deployments=[
            {
                "metadata": {"name": "web", "namespace": NS},
                "spec": {"replicas": 0},
                "status": {"readyReplicas": 0},
            }
        ]
    )
    result = execute_approved_command(
        command="oc scale deploy/web --replicas=2",
        namespace=NS,
        client_factory=lambda: client,
    )
    assert result["executed"] is True
    assert client.deployments[0]["spec"]["replicas"] == 2


@pytest.mark.asyncio
async def test_approve_handoff_when_flag_off(monkeypatch):  # TC-E7-01
    from app.agentic_diag.manager import AgenticDiagManager, _Job

    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_EXECUTE_APPROVED", False)
    mgr = AgenticDiagManager()
    job = _Job(
        key="j1",
        scan_id="s1",
        namespace="ns",
        app="web",
        overall_status="fail",
        status="needs_approval",
        approval={"command": "oc scale deploy/web --replicas=2", "status": "pending"},
    )
    mgr._jobs[job.key] = job
    ok = await mgr.apply_approval(job.key, "approve")
    assert ok
    assert job.status == "complete"
    assert "not executed" in (job.findings[0].get("suggestion") or "").lower()
