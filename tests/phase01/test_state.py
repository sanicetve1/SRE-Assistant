"""TC-01, TC-02, TC-06, TC-07 — state helpers and migration."""

from app.agent.migrate import migrate_state
from app.agent.state import (
    Message,
    append_message,
    create_initial_state,
    reset_run_scope,
)


def test_create_initial_state():
    """TC-01: initial state has v1 schema and empty session fields."""
    state = create_initial_state()

    assert state["schema_version"] == 1
    assert state["turn_count"] == 0
    assert state["active_subjects"] == []
    assert state["facts"] == []
    assert state["messages_recent"] == []
    assert state["messages_summary"] is None
    assert state["iteration_count"] == 0
    assert state["evidence_this_turn"] == []
    assert state["status"] == "done"


def test_reset_run_scope_preserves_session():
    """TC-02: run fields cleared; session fields preserved."""
    state = create_initial_state()
    state["turn_count"] = 3
    state["messages_recent"] = [Message(role="user", content="hi", turn=1)]
    state["iteration_count"] = 5
    state["evidence_this_turn"] = [{"tool": "x"}]
    state["pending_tool_calls"] = [{"name": "add"}]
    state["resolution_hints"] = [{"entity": {}, "confidence": 0.9, "reason": "r"}]

    reset_run_scope(state)

    assert state["turn_count"] == 3
    assert len(state["messages_recent"]) == 1
    assert state["iteration_count"] == 0
    assert state["evidence_this_turn"] == []
    assert state["pending_tool_calls"] == []
    assert state["resolution_hints"] == []


def test_messages_recent_limit():
    """TC-06: oldest message dropped when limit exceeded."""
    state = create_initial_state()
    for i in range(20):
        append_message(state, role="user", content=f"message {i + 1}", max_messages=20)
    assert len(state["messages_recent"]) == 20

    append_message(state, role="user", content="message 21", max_messages=20)

    assert len(state["messages_recent"]) == 20
    contents = [m["content"] for m in state["messages_recent"]]
    assert "message 1" not in contents  # oldest dropped (FIFO)
    assert "message 21" in contents


def test_migrate_state_v1_noop():
    """TC-07: v1 migration is a no-op and raises no error."""
    state = create_initial_state()
    state["turn_count"] = 2
    state["messages_recent"] = [Message(role="user", content="hi", turn=1)]

    migrated = migrate_state(state)

    assert migrated["schema_version"] == 1
    assert migrated["turn_count"] == 2
    assert len(migrated["messages_recent"]) == 1
