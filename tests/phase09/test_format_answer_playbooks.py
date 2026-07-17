"""TC-96: format_answer applies playbook suggestions for OCP profile."""

import pytest

from app.agent.nodes.format_answer import format_answer
from app.agent.state import Fact, create_initial_state


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")


async def test_format_answer_appends_playbook_steps(ocp_env):
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = (
        "## Finding\nredis-abc is in CrashLoopBackOff.\n\n"
        "## Evidence\n- pod list\n\n"
        "## Assessment\nRestart loop.\n\n"
        "## Operator actions\n"
        "1. Fix the crashing app.\n\n"
        "## Risk\nread-only"
    )
    state["evidence_this_turn"] = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": "table", "error": None}
    ]
    state["facts"] = [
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
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert "Playbook (crash_loop_backoff)" in state["final_answer"]
    assert state["status"] == "done"


async def test_iteration_fallback_includes_playbooks(ocp_env):
    state = create_initial_state()
    state["status"] = "gathering"
    state["final_answer"] = None
    state["evidence_this_turn"] = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": "pods"}
    ]
    state["facts"] = [
        Fact(
            subject="app-backend/redis-abc",
            subject_type="pod",
            key="symptom",
            value="CrashLoopBackOff",
            source="ocp-mcp:pods_list",
            turn=1,
        ),
    ]
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert "## Finding" in state["final_answer"]
    assert "Playbook (crash_loop_backoff)" in state["final_answer"]
