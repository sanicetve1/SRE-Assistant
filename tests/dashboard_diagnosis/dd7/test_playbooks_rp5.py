"""RP5 — expanded remediation playbooks for engine causes."""

from __future__ import annotations

from app.agentic_diag.evidence_pack import build_evidence_pack
from app.agentic_diag.playbooks import build_remediation_plan, covered_root_causes, first_mutate_step
from app.diagnostic.types import CauseId
from typing import get_args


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
            "enrichment": {
                "rollout": {"desired": 0, "ready": 0},
                "startup_triage": {"findings": [], "log_snippets": []},
            },
        }
    )


def test_playbooks_cover_all_cause_ids():
    causes = set(get_args(CauseId))
    covered = covered_root_causes()
    missing = causes - covered
    assert not missing, f"Missing playbooks for: {sorted(missing)}"


def test_scaled_to_zero_gates_scale_mutate():
    plan = build_remediation_plan(_pack("scaled_to_zero", "sre-scaled-zero"))
    assert plan.root_cause == "scaled_to_zero"
    mutate = first_mutate_step(plan)
    assert mutate is not None
    assert "oc scale" in (mutate.command or "")
    assert "--replicas=" in (mutate.command or "")


def test_readiness_and_port_and_route_playbooks():
    for root in ("readiness_failing", "port_mismatch", "route_not_admitted", "route_missing"):
        plan = build_remediation_plan(_pack(root))
        assert plan.root_cause == root
        assert len(plan.steps) >= 4
        assert any(s.kind == "verify" for s in plan.steps)


def test_selector_mismatch_no_approve_mutate():
    """Service patch is advisory; do not force delete-pod Approve."""
    plan = build_remediation_plan(_pack("selector_mismatch", "sre-selector-mismatch"))
    assert first_mutate_step(plan) is None
    assert any("patch svc" in (s.command or "") for s in plan.steps)


def test_oom_killed_is_specialized():
    plan = build_remediation_plan(_pack("oom_killed"))
    assert any("OOM" in s.title or "memory" in s.title.lower() for s in plan.steps)
    mutate = first_mutate_step(plan)
    assert mutate is not None
    assert "oc delete pod" in (mutate.command or "")


def test_platform_causes_have_playbooks():
    for root in (
        "rollout_stuck",
        "resource_quota_exceeded",
        "network_policy_blocked",
        "pdb_blocks_disruption",
        "pvc_pending",
        "service_account_forbidden",
        "image_pull_secret_missing",
        "secret_key_missing",
        "ingress_platform_degraded",
    ):
        plan = build_remediation_plan(_pack(root))
        assert len(plan.steps) >= 3
