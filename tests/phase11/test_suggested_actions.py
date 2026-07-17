"""Suggested actions = operator leftovers (not read-tool homework)."""

import pytest

from app.agent.nodes.format_answer import format_answer
from app.agent.state import Fact, create_initial_state
from app.agent.suggested_actions import build_suggested_actions
from tests.phase07.fake_mcp import POD_LIST


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["app-backend"])


def test_crashloop_suggests_operator_restart_not_read_homework(ocp_env):
    state = create_initial_state()
    state["evidence_this_turn"] = [
        {
            "tool": "ocp-mcp:pods_list",
            "args": {"namespace": "app-backend"},
            "ok": True,
            "output": POD_LIST,
        }
    ]
    actions = build_suggested_actions(state)
    commands = [a["command"] for a in actions]
    assert any("oc delete pod" in c and "redis-abc" in c for c in commands)
    assert not any(c.startswith("oc logs") for c in commands)
    assert not any(c.startswith("oc get events") for c in commands)


def test_math_profile_returns_no_actions(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["mock-math"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "math")
    state = create_initial_state()
    state["evidence_this_turn"] = [
        {"tool": "mock-math:add", "ok": True, "output": "8"}
    ]
    assert build_suggested_actions(state) == []


def test_blocked_tool_offers_manual_oc(ocp_env):
    state = create_initial_state()
    state["current_question"] = "investigate app-backend"
    state["evidence_this_turn"] = [
        {
            "tool": "ocp-mcp:events_list",
            "args": {"namespace": "app-backend"},
            "ok": False,
            "output": None,
            "error": "namespace 'app-backend' is outside WATCH_NAMESPACES",
        }
    ]
    state["facts"] = [
        Fact(
            subject="app-backend",
            subject_type="namespace",
            key="name",
            value="app-backend",
            source="test",
            turn=1,
        )
    ]
    actions = build_suggested_actions(state)
    assert any("oc get events" in a["command"] for a in actions)
    assert any("could not run" in a["reason"].lower() for a in actions)


async def test_format_answer_populates_operator_actions(ocp_env):
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "## Finding\nIssue.\n\n## Risk\nread-only"
    state["evidence_this_turn"] = [
        {
            "tool": "ocp-mcp:pods_list",
            "args": {"namespace": "app-backend"},
            "ok": True,
            "output": POD_LIST,
        }
    ]
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert len(state["suggested_actions"]) >= 1
    assert state["suggested_actions"][0]["command"].startswith("oc ")


async def test_clarification_clears_suggested_actions(ocp_env):
    state = create_initial_state()
    state["status"] = "clarifying"
    state["resolution_hints"] = []
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert state["suggested_actions"] == []


def test_app_scoped_config_error_suggests_recreate_not_neighbor(ocp_env):
    state = create_initial_state()
    state["current_question"] = (
        "Investigate ONLY app 'flow-broken' in namespace 'sanicetve1-dev'. "
        "Scope: resources labeled app=flow-broken."
    )
    state["facts"] = [
        Fact(
            subject="sanicetve1-dev/flow-healthy-5c97f4b84c-vsmsj",
            subject_type="pod",
            key="phase",
            value="Running",
            source="test",
            turn=1,
        ),
        Fact(
            subject="sanicetve1-dev/flow-broken-7d9f8c6b5-abcde",
            subject_type="pod",
            key="symptom",
            value="CreateContainerConfigError",
            source="test",
            turn=1,
        ),
        Fact(
            subject="sanicetve1-dev/flow-broken-7d9f8c6b5-abcde",
            subject_type="pod",
            key="severity",
            value="high",
            source="test",
            turn=1,
        ),
    ]
    state["evidence_this_turn"] = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": "mixed"},
        {
            "tool": "ocp-mcp:resources_list",
            "ok": False,
            "output": None,
            "error": 'failed to list resources: no matches for kind "Route" in version "v1"',
        },
    ]
    actions = build_suggested_actions(state)
    commands = [a["command"] for a in actions]
    assert any("oc delete pod" in c and "flow-broken" in c for c in commands)
    assert not any("flow-healthy" in c for c in commands)
    # Failed secondary read must not outrank playbook remediation
    assert not any("resources_list" in a["action"] for a in actions)
    assert not any("oc get deploy,rs,route,svc" in c for c in commands)


def test_failed_tool_fallback_only_when_no_playbook_remediation(ocp_env):
    """Generic policy: tool-failure oc cards appear only without remediations."""
    state = create_initial_state()
    state["current_question"] = "investigate namespace app-backend"
    state["evidence_this_turn"] = [
        {
            "tool": "ocp-mcp:events_list",
            "args": {"namespace": "app-backend"},
            "ok": False,
            "output": None,
            "error": "namespace 'app-backend' is outside WATCH_NAMESPACES",
        }
    ]
    state["facts"] = [
        Fact(
            subject="app-backend",
            subject_type="namespace",
            key="name",
            value="app-backend",
            source="test",
            turn=1,
        )
    ]
    actions = build_suggested_actions(state)
    assert any("oc get events" in a["command"] for a in actions)


def test_no_pods_scales_statefulset_not_deployment(ocp_env):
    """Generic: scale the workload kind from context, never invent deploy/ for STS."""
    state = create_initial_state()
    state["current_question"] = (
        "Investigate ONLY app 'flow-degraded' in namespace 'sanicetve1-dev'. "
        "Workload context: StatefulSet 0/0 ready · latest · rollout 23h ago"
    )
    state["facts"] = [
        Fact(
            subject="sanicetve1-dev",
            subject_type="namespace",
            key="pod_count",
            value="0",
            source="test",
            turn=1,
        )
    ]
    actions = build_suggested_actions(state)
    commands = [a["command"] for a in actions]
    assert any("oc scale sts/flow-degraded" in c for c in commands)
    assert not any("oc scale deploy/" in c for c in commands)


def test_no_pods_does_not_scale_when_desired_replicas_gt_zero(ocp_env):
    """Scale is only for scaled-to-zero; desired>0 means a different blocker."""
    state = create_initial_state()
    state["current_question"] = (
        "Investigate ONLY app 'myapp' in namespace 'app-backend'. "
        "Workload context: Deployment 0/2 ready"
    )
    state["facts"] = [
        Fact(
            subject="app-backend",
            subject_type="namespace",
            key="pod_count",
            value="0",
            source="test",
            turn=1,
        )
    ]
    actions = build_suggested_actions(state)
    assert not any("oc scale" in a["command"] for a in actions)


def test_no_pods_scales_deployment_when_context_says_deploy(ocp_env):
    state = create_initial_state()
    state["current_question"] = (
        "Investigate ONLY app 'web' in namespace 'app-backend'. "
        "Workload context: Deployment 0/0 ready"
    )
    state["facts"] = [
        Fact(
            subject="app-backend",
            subject_type="namespace",
            key="pod_count",
            value="0",
            source="test",
            turn=1,
        )
    ]
    actions = build_suggested_actions(state)
    assert any("oc scale deploy/web" in a["command"] for a in actions)
