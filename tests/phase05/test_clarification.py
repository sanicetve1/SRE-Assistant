"""TC-28..TC-32: low-confidence resolution routes to clarification."""

from app.agent.orchestrator import run_turn
from tests.phase03.fake_llm import FakeLLM, answer, tool_call


def _last_assistant(state) -> str:
    return [m for m in state["messages_recent"] if m["role"] == "assistant"][-1][
        "content"
    ]


async def _seed_two_results(thread: str, store) -> None:
    """Turn 1 -> result 8, turn 2 -> result 6 (deterministic mode, no LLM)."""
    await run_turn(thread, "add 5 3", store=store)
    await run_turn(thread, "subtract 10 4", store=store)


async def test_ambiguous_other_asks_instead_of_guessing(store):
    """TC-28: 'the other result' with two candidates -> disambiguation question."""
    thread = "anonymous:p5-other"
    await _seed_two_results(thread, store)

    llm = FakeLLM([])  # must never be invoked
    state = await run_turn(
        thread, "add 1 to the other result", store=store, llm=llm
    )
    reply = _last_assistant(state)
    assert "Which one should I use?" in reply
    assert "result 8" in reply and "result 6" in reply
    assert llm.captured_prompts == []  # LLM was skipped entirely


async def test_reference_without_memory_asks_for_specifics(store):
    """TC-29: 'that' on a brand-new thread -> can't resolve -> ask."""
    llm = FakeLLM([])
    state = await run_turn(
        "anonymous:p5-nomem", "subtract 2 from that", store=store, llm=llm
    )
    reply = _last_assistant(state)
    assert "don't have a matching one" in reply
    assert llm.captured_prompts == []


async def test_no_tools_run_and_no_facts_extracted_when_clarifying(store):
    """TC-30: the clarification turn leaves session memory untouched."""
    thread = "anonymous:p5-untouched"
    await _seed_two_results(thread, store)

    state = await run_turn(
        thread, "add 1 to the other result", store=store, llm=FakeLLM([])
    )
    assert [s["name"] for s in state["active_subjects"]] == ["6", "8"]  # unchanged
    assert len(state["facts"]) == 2  # nothing new


async def test_user_recovers_after_clarification(store):
    """TC-31: answering the question with 'the first one' resolves and proceeds."""
    thread = "anonymous:p5-recover"
    await _seed_two_results(thread, store)
    await run_turn(thread, "add 1 to the other result", store=store, llm=FakeLLM([]))

    llm = FakeLLM(
        [tool_call("mock-math__add", {"a": 8, "b": 1}), answer("That gives 9.")]
    )
    state = await run_turn(thread, "the first one, add 1 to it", store=store, llm=llm)
    assert _last_assistant(state) == "That gives 9."
    assert len(llm.captured_prompts) == 2  # LLM ran this time
    assert state["turn_count"] == 4


async def test_confident_references_still_flow_to_tools(store):
    """TC-32: 0.9-confidence references do NOT trigger clarification."""
    thread = "anonymous:p5-confident"
    await _seed_two_results(thread, store)

    llm = FakeLLM(
        [tool_call("mock-math__subtract", {"a": 6, "b": 2}), answer("4.")]
    )
    state = await run_turn(thread, "subtract 2 from that", store=store, llm=llm)
    assert _last_assistant(state) == "4."
    assert len(llm.captured_prompts) == 2


async def test_clarification_works_in_deterministic_mode_too(store):
    """TC-33: routing lives in the shared graph — works without any LLM."""
    thread = "anonymous:p5-det"
    await _seed_two_results(thread, store)

    state = await run_turn(thread, "add 1 to the other result", store=store)
    reply = _last_assistant(state)
    assert "Which one should I use?" in reply
