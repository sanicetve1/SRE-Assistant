"""Suggested actions must survive save_session (attached to assistant message)."""

import pytest

from app.agent.nodes.save_session import make_save_session
from app.agent.state import create_initial_state


@pytest.mark.asyncio
async def test_save_session_persists_suggested_actions_on_assistant_message(store):
    state = create_initial_state()
    state["turn_count"] = 1
    state["current_question"] = "why is redis down?"
    state["final_answer"] = "## Finding\nCrashLoopBackOff on redis-abc"
    state["suggested_actions"] = [
        {
            "action": "Tail pod logs",
            "command": "oc logs -n app-backend redis-abc --tail=50",
            "reason": "crash_loop_backoff",
            "risk": "read-only",
        }
    ]

    save = make_save_session(store)
    await save(state, {"configurable": {"thread_id": "anonymous:persist-actions"}})

    loaded = await store.load("anonymous:persist-actions")
    assert loaded is not None
    # Run-scope field is cleared after save
    assert loaded.get("suggested_actions") in ([], None)
    assistant = [m for m in loaded["messages_recent"] if m["role"] == "assistant"]
    assert len(assistant) == 1
    actions = assistant[0].get("suggested_actions") or []
    assert len(actions) == 1
    assert "redis-abc" in actions[0]["command"]
