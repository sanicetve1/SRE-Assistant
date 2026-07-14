"""TC-03, TC-05 — SessionStore round-trip and thread isolation."""

from app.agent.state import Message, create_initial_state


async def test_session_store_round_trip(store):
    """TC-03: save + load preserves session fields."""
    state = create_initial_state()
    state["turn_count"] = 1
    state["messages_recent"] = [Message(role="user", content="hello", turn=1)]

    await store.save("anonymous:tc03", state)
    loaded = await store.load("anonymous:tc03")

    assert loaded is not None
    assert loaded["turn_count"] == 1
    assert len(loaded["messages_recent"]) == 1
    assert loaded["messages_recent"][0]["content"] == "hello"
    assert loaded["schema_version"] == 1


async def test_load_missing_thread_returns_none(store):
    """Loading an unknown thread_id returns None (not an error)."""
    assert await store.load("anonymous:does-not-exist") is None


async def test_thread_isolation(store):
    """TC-05: different thread_ids do not share state."""
    state_a = create_initial_state()
    state_a["turn_count"] = 1
    state_b = create_initial_state()
    state_b["turn_count"] = 5

    await store.save("anonymous:a", state_a)
    await store.save("anonymous:b", state_b)

    loaded_a = await store.load("anonymous:a")
    loaded_b = await store.load("anonymous:b")

    assert loaded_a["turn_count"] == 1
    assert loaded_b["turn_count"] == 5
