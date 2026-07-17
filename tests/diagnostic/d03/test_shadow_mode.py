"""D03 — shadow mode attaches diagnosis without changing answers."""

from __future__ import annotations

import pytest

from app.agent.nodes.format_answer import format_answer
from app.agent.state import create_initial_state
from app.agent.suggested_actions import build_suggested_actions
from app.diagnostic.runtime import refresh_diagnosis


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["sanicetve1-dev"])


async def test_mode_off_no_diagnosis(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "off")
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "## Finding\nIssue.\n\n## Risk\nread-only"
    state["current_question"] = (
        "Investigate ONLY app 'flow-degraded' in namespace 'sanicetve1-dev'. "
        "Workload context: StatefulSet 0/0 ready"
    )
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert state.get("diagnosis") in (None, {})


async def test_shadow_sets_diagnosis_answer_unchanged(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "shadow")
    state = create_initial_state()
    state["status"] = "answering"
    answer = (
        "## Finding\nCustom LLM text.\n\n"
        "## Evidence\n- x\n\n"
        "## Assessment\ny\n\n"
        "## Operator actions\nNone\n\n"
        "## Risk\nread-only"
    )
    state["final_answer"] = answer
    state["current_question"] = (
        "Investigate ONLY app 'flow-degraded' in namespace 'sanicetve1-dev'. "
        "Dashboard failing hops: Endpoints=fail. "
        "Workload context: StatefulSet 0/0 ready"
    )
    before_actions = build_suggested_actions(
        {**state, "diagnosis": None, "facts": [], "evidence_this_turn": []}
    )
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert state.get("diagnosis") is not None
    assert state["diagnosis"]["root_cause"] == "scaled_to_zero"
    # Shadow must not rewrite Finding via engine binder
    assert "Custom LLM text" in state["final_answer"]
    assert "Engine:" not in state["final_answer"]


async def test_math_skips_diagnosis(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["mock-math"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "math")
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "shadow")
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "8"
    state["current_question"] = "what is 5 plus 3"
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert state.get("diagnosis") is None


def test_refresh_diagnosis_catches_errors(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "shadow")

    def boom(_state):
        raise RuntimeError("boom")

    monkeypatch.setattr(
        "app.diagnostic.runtime.build_snapshot_from_state", boom
    )
    state = create_initial_state()
    state["current_question"] = (
        "Investigate ONLY app 'x' in namespace 'sanicetve1-dev'"
    )
    assert refresh_diagnosis(state) is None
    assert state.get("diagnosis") is None
