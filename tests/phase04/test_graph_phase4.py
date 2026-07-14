"""TC-26/TC-27: end-to-end session memory through the graph."""

from langchain_core.messages import SystemMessage

from app.agent.orchestrator import run_turn
from app.agent.session_store import SqliteSessionStore
from tests.phase03.fake_llm import FakeLLM, answer, tool_call


def _last_assistant(state) -> str:
    return [m for m in state["messages_recent"] if m["role"] == "assistant"][-1][
        "content"
    ]


async def test_facts_accumulate_and_hints_reach_the_llm(store):
    """Gate B core: turn 1 computes 8; turn 2 'that' hint carries 8 to the LLM."""
    thread = "anonymous:p4-memory"

    llm1 = FakeLLM([tool_call("mock-math__add", {"a": 5, "b": 3}), answer("It is 8.")])
    state1 = await run_turn(thread, "what is 5 plus 3?", store=store, llm=llm1)
    assert state1["active_subjects"][0]["name"] == "8"
    assert state1["facts"][0]["value"] == "add(a=5, b=3)"

    llm2 = FakeLLM(
        [tool_call("mock-math__subtract", {"a": 8, "b": 2}), answer("That gives 6.")]
    )
    state2 = await run_turn(thread, "subtract 2 from that", store=store, llm=llm2)
    assert _last_assistant(state2) == "That gives 6."

    # The memory block must be in the prompt with the fact AND the hint
    system_msgs = [
        m for m in llm2.captured_prompts[0] if isinstance(m, SystemMessage)
    ]
    memory = next(m.content for m in system_msgs if "Session memory" in m.content)
    assert "result 8: computed_by = add(a=5, b=3)" in memory
    assert "likely refers to" in memory
    assert "result 8 (confidence 0.9, most_recent_subject)" in memory

    # Turn 2's result was extracted too, newest first
    assert [s["name"] for s in state2["active_subjects"]] == ["6", "8"]


async def test_first_result_hint_after_two_computations(store):
    """'the first result' resolves to the earliest subject, not the latest."""
    thread = "anonymous:p4-first"
    await run_turn(
        thread, "what is 5 plus 3?", store=store,
        llm=FakeLLM([tool_call("mock-math__add", {"a": 5, "b": 3}), answer("8")]),
    )
    await run_turn(
        thread, "subtract 2 from that", store=store,
        llm=FakeLLM([tool_call("mock-math__subtract", {"a": 8, "b": 2}), answer("6")]),
    )

    llm3 = FakeLLM([tool_call("mock-math__add", {"a": 8, "b": 10}), answer("18")])
    state3 = await run_turn(thread, "add 10 to the first result", store=store, llm=llm3)

    memory = next(
        m.content
        for m in llm3.captured_prompts[0]
        if isinstance(m, SystemMessage) and "Session memory" in m.content
    )
    assert "result 8 (confidence 0.9, ordinal_first)" in memory
    assert _last_assistant(state3) == "18"


async def test_memory_survives_new_store_instance(db_path):
    """Facts and subjects persist in SQLite, not just in process memory."""
    thread = "anonymous:p4-persist"
    store1 = SqliteSessionStore(db_path=db_path)
    await run_turn(
        thread, "what is 5 plus 3?", store=store1,
        llm=FakeLLM([tool_call("mock-math__add", {"a": 5, "b": 3}), answer("8")]),
    )

    store2 = SqliteSessionStore(db_path=db_path)  # fresh connection, same DB
    loaded = await store2.load(thread)
    assert loaded["active_subjects"][0]["name"] == "8"
    assert loaded["facts"][0]["source"] == "mock-math:add"


async def test_deterministic_mode_also_extracts_facts(store):
    """Fact extraction lives in save_session, so no-LLM mode benefits too."""
    state = await run_turn("anonymous:p4-det", "add 5 3", store=store)
    assert state["active_subjects"][0]["name"] == "8"
    assert state["facts"][0]["subject"] == "8"
