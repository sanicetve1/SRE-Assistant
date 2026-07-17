"""D05 — full mode binds report + suggestions to Diagnosis."""

from __future__ import annotations

import pytest

from app.agent.nodes.format_answer import format_answer
from app.agent.state import create_initial_state


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["sanicetve1-dev"])


async def test_full_binds_sts_scale(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "full")
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = (
        "## Finding\nLLM guess deploy scale.\n\n"
        "## Evidence\n- x\n\n"
        "## Assessment\ny\n\n"
        "## Operator actions\n1. scale deploy\n\n"
        "## Risk\noperator"
    )
    state["current_question"] = (
        "Investigate ONLY app 'flow-degraded' in namespace 'sanicetve1-dev'. "
        "Dashboard failing hops: Endpoints=fail (0 ready). "
        "Workload context: StatefulSet 0/0 ready"
    )
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert state["diagnosis"]["root_cause"] == "scaled_to_zero"
    assert "Engine:" in state["final_answer"]
    assert any("sts/flow-degraded" in a["command"] for a in state["suggested_actions"])
    assert not any("deploy/flow-degraded" in a["command"] for a in state["suggested_actions"])


async def test_full_config_error_suggestions(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "full")
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "## Finding\nx\n\n## Risk\nread-only"
    state["current_question"] = (
        "Investigate ONLY app 'flow-broken' in namespace 'sanicetve1-dev'."
    )
    state["facts"] = [
        {
            "subject": "sanicetve1-dev/flow-broken-abc",
            "subject_type": "pod",
            "key": "symptom",
            "value": "CreateContainerConfigError",
            "source": "test",
            "turn": 1,
        }
    ]
    state["evidence_this_turn"] = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": "CreateContainerConfigError"}
    ]
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert state["diagnosis"]["root_cause"] == "config_key_missing"
    assert any("delete pod" in a["command"] for a in state["suggested_actions"])


def test_gather_does_not_bind_suggestions(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "gather")
    from app.diagnostic.modes import engine_binds_verdict

    assert engine_binds_verdict() is False


async def test_off_unchanged_path(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "off")
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "## Finding\nKeep me.\n\n## Risk\nread-only"
    state["current_question"] = (
        "Investigate ONLY app 'flow-degraded' in namespace 'sanicetve1-dev'. "
        "Workload context: StatefulSet 0/0 ready"
    )
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert "Keep me" in state["final_answer"]
    assert "Engine:" not in state["final_answer"]
