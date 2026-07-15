"""TC-110–TC-112: playbook hint generation for multi-tool investigation."""

from app.agent.playbook_hints import (
    format_playbook_hint_block,
    pending_playbook_tools,
    tools_run_this_turn,
)
from app.agent.state import Fact, create_initial_state
from tests.phase07.fake_mcp import POD_LIST


def _crashloop_facts() -> list[Fact]:
    return [
        Fact(
            subject="app-backend/redis-abc",
            subject_type="pod",
            key="symptom",
            value="CrashLoopBackOff",
            source="ocp-mcp:pods_list",
            turn=1,
        ),
        Fact(
            subject="app-backend/redis-abc",
            subject_type="pod",
            key="severity",
            value="high",
            source="ocp-mcp:pods_list",
            turn=1,
        ),
    ]


def test_tools_run_this_turn_extracts_short_names():
    evidence = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": "x"},
        {"tool": "ocp-mcp:events_list", "ok": False, "error": "denied"},
    ]
    assert tools_run_this_turn(evidence) == {"pods_list"}


def test_pods_list_in_namespace_counts_as_pods_list():
    evidence = [
        {"tool": "ocp-mcp:pods_list_in_namespace", "ok": True, "output": POD_LIST}
    ]
    assert tools_run_this_turn(evidence) == {"pods_list"}


def test_pending_playbook_tools_after_pods_list_only():
    evidence = [{"tool": "ocp-mcp:pods_list", "ok": True, "output": POD_LIST}]
    pending = pending_playbook_tools(_crashloop_facts(), evidence)
    assert "pods_log" in pending
    assert "events_list" in pending
    assert "pods_list" not in pending


def test_pending_empty_when_playbook_tools_ran():
    evidence = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": POD_LIST},
        {"tool": "ocp-mcp:pods_log", "ok": True, "output": "log line"},
        {"tool": "ocp-mcp:events_list", "ok": True, "output": "events"},
        {"tool": "ocp-mcp:pods_get", "ok": True, "output": "pod"},
    ]
    assert pending_playbook_tools(_crashloop_facts(), evidence) == []


def test_format_hint_block_after_pods_list(ocp_env):
    state = create_initial_state()
    state["evidence_this_turn"] = [
        {
            "tool": "ocp-mcp:pods_list",
            "args": {"namespace": "app-backend"},
            "ok": True,
            "output": POD_LIST,
        }
    ]
    block = format_playbook_hint_block(state)
    assert block is not None
    assert "crash_loop_backoff" in block
    assert "pods_log" in block
    assert "Do NOT produce a final answer" in block


def test_format_hint_none_without_evidence(ocp_env):
    state = create_initial_state()
    assert format_playbook_hint_block(state) is None


def test_format_hint_none_for_math_profile(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["mock-math"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "math")
    state = create_initial_state()
    state["evidence_this_turn"] = [
        {"tool": "mock-math:add", "ok": True, "output": "8"}
    ]
    assert format_playbook_hint_block(state) is None
