"""TC-04, TC-08, TC-09 — two-turn persistence through the graph."""

import os

from app.agent.orchestrator import run_turn


async def test_graph_turn1_completes(store, db_path):
    """TC-08: turn 1 reaches END; checkpoint file exists."""
    state = await run_turn("anonymous:tc08", "first message", store=store)

    assert state["turn_count"] == 1
    assert state["status"] == "done"
    assert os.path.exists(db_path)


async def test_two_turns_same_thread(store):
    """TC-04: turn_count increments; messages accumulate."""
    await run_turn("anonymous:tc04", "hello turn 1", store=store)
    state2 = await run_turn("anonymous:tc04", "hello turn 2", store=store)

    assert state2["turn_count"] == 2
    contents = [m["content"] for m in state2["messages_recent"]]
    assert any("hello turn 2" in c for c in contents)
    # user + assistant per turn
    assert len(state2["messages_recent"]) >= 4


async def test_graph_turn2_loads_prior_messages(store):
    """TC-09: prior turn's messages visible in state; run scope reset."""
    await run_turn("anonymous:tc09", "remember this", store=store)
    state2 = await run_turn("anonymous:tc09", "second turn", store=store)

    contents = [m["content"] for m in state2["messages_recent"]]
    assert any("remember this" in c for c in contents)
    assert state2["turn_count"] == 2
    assert state2["iteration_count"] == 0
    assert state2["evidence_this_turn"] == []
