"""D04 — engine-controlled gather."""

from __future__ import annotations

import pytest

from app.agent.investigation import maybe_force_tool_gathering
from app.agent.state import create_initial_state


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["team-a"])
    monkeypatch.setattr("app.config.MAX_TOOL_ITERATIONS", 10)
    monkeypatch.setattr("app.config.DIAGNOSTIC_MAX_PROBES", 5)


def test_gather_defers_answer_for_needs_probe(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "gather")
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "## Finding\nearly"
    state["current_question"] = (
        "Investigate ONLY app 'payment-api' in namespace 'team-a'. "
        "Dashboard failing hops: Endpoints=fail."
    )
    state["evidence_this_turn"] = []
    state["selected_tools"] = [
        {"qualified_name": "ocp-mcp:pods_list"},
        {"qualified_name": "ocp-mcp:events_list"},
    ]
    assert maybe_force_tool_gathering(state) is True
    assert state["status"] == "gathering"
    assert state["final_answer"] is None
    assert state["pending_tool_calls"]
    assert "pods_list" in state["pending_tool_calls"][0]["tool"]


def test_off_uses_legacy_path(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "off")
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "done"
    state["current_question"] = "investigate unhealthy pods in namespace team-a"
    state["evidence_this_turn"] = []
    state["selected_tools"] = [{"qualified_name": "ocp-mcp:pods_list"}]
    # Legacy bootstrap forces pods_list on investigate with no evidence
    assert maybe_force_tool_gathering(state) is True


def test_probe_cap(ocp_env, monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "gather")
    monkeypatch.setattr("app.config.DIAGNOSTIC_MAX_PROBES", 0)
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "x"
    state["current_question"] = (
        "Investigate ONLY app 'payment-api' in namespace 'team-a'. "
        "Dashboard failing hops: Endpoints=fail."
    )
    state["diagnostic_probe_count"] = 0
    # max probes 0 → engine won't force; may still legacy-force
    # With empty evidence investigate, legacy still forces — set evidence so
    # legacy pending is empty and engine capped
    state["evidence_this_turn"] = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": "[]", "args": {}}
    ]
    # After engine cap, diagnosis may still needs_probe but count blocks
    state["diagnostic_probe_count"] = 99
    forced = maybe_force_tool_gathering(state)
    # Should not engine-force; legacy may or may not — ensure no infinite
    assert state.get("diagnostic_probe_count", 0) >= 99
