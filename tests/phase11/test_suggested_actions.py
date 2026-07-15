"""TC-118–TC-123: suggested oc command generation."""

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


def test_crashloop_generates_logs_and_events_commands(ocp_env):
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
    assert any("oc logs -n app-backend redis-abc" in c for c in commands)
    assert any("oc get events -n app-backend" in c for c in commands)
    assert all(a["risk"] == "read-only" for a in actions)


def test_math_profile_returns_no_actions(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["mock-math"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "math")
    state = create_initial_state()
    state["evidence_this_turn"] = [
        {"tool": "mock-math:add", "ok": True, "output": "8"}
    ]
    assert build_suggested_actions(state) == []


def test_commands_use_active_subject_when_no_symptom(ocp_env):
    state = create_initial_state()
    state["active_subjects"] = [
        {
            "type": "pod",
            "name": "payment-service-xyz",
            "namespace": "app-backend",
            "last_mentioned_turn": 1,
        }
    ]
    state["facts"] = [
        Fact(
            subject="app-backend/payment-service-xyz",
            subject_type="pod",
            key="phase",
            value="Running",
            source="test",
            turn=1,
        )
    ]
    state["evidence_this_turn"] = [
        {"tool": "ocp-mcp:pods_get", "ok": True, "output": "{}"}
    ]
    actions = build_suggested_actions(state)
    assert any("payment-service-xyz" in a["command"] for a in actions)


async def test_format_answer_populates_suggested_actions(ocp_env):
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
