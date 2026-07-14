"""TC-18..TC-22: the agent_think <-> run_tools loop with a scripted FakeLLM."""

from langchain_core.messages import SystemMessage, ToolMessage

from app import config as app_config
from app.agent.orchestrator import run_turn
from tests.phase03.fake_llm import FakeLLM, answer, tool_call


def _last_assistant(state) -> str:
    return [m for m in state["messages_recent"] if m["role"] == "assistant"][-1][
        "content"
    ]


async def test_direct_answer_without_tools(store):
    """TC-18: greeting -> LLM answers directly, no tool calls."""
    llm = FakeLLM([answer("Hello! Ask me a math question.")])
    state = await run_turn("anonymous:p3-hello", "hi there", store=store, llm=llm)
    assert _last_assistant(state) == "Hello! Ask me a math question."
    assert len(llm.captured_prompts) == 1
    # Tools were offered to the model
    assert {t["function"]["name"] for t in llm.bound_tools} == {
        "mock-math__add",
        "mock-math__subtract",
    }


async def test_one_tool_round_then_answer(store):
    """TC-19: 'what is 5 plus 3' -> tool call -> evidence -> final answer."""
    llm = FakeLLM(
        [
            tool_call("mock-math__add", {"a": 5, "b": 3}),
            answer("5 plus 3 is 8."),
        ]
    )
    state = await run_turn(
        "anonymous:p3-add", "what is 5 plus 3?", store=store, llm=llm
    )
    assert _last_assistant(state) == "5 plus 3 is 8."

    # Second LLM call must have seen the tool result as a ToolMessage
    second_prompt = llm.captured_prompts[1]
    tool_msgs = [m for m in second_prompt if isinstance(m, ToolMessage)]
    assert len(tool_msgs) == 1
    assert tool_msgs[0].content == "8"
    # System prompt present on every call
    assert isinstance(second_prompt[0], SystemMessage)


async def test_iteration_cap_produces_fallback(store, monkeypatch):
    """TC-20: model keeps requesting tools -> loop stops at MAX_TOOL_ITERATIONS."""
    monkeypatch.setattr(app_config, "MAX_TOOL_ITERATIONS", 2)
    llm = FakeLLM(
        [
            tool_call("mock-math__add", {"a": 1, "b": 1}, "call_1"),
            tool_call("mock-math__add", {"a": 2, "b": 2}, "call_2"),
            tool_call("mock-math__add", {"a": 3, "b": 3}, "call_3"),  # cap hits here
        ]
    )
    state = await run_turn("anonymous:p3-cap", "loop forever", store=store, llm=llm)
    reply = _last_assistant(state)
    assert "tool-call limit" in reply
    assert "mock-math:add -> 2" in reply  # gathered evidence is surfaced
    # Exactly 3 think calls: 2 tool rounds + 1 that got cut off
    assert len(llm.captured_prompts) == 3


async def test_blocked_tool_error_fed_back_to_llm(store):
    """TC-21: unknown tool is denied by policy; the model sees the error."""
    llm = FakeLLM(
        [
            tool_call("mock-math__multiply", {"a": 5, "b": 3}),
            answer("I don't have a multiply tool, sorry."),
        ]
    )
    state = await run_turn(
        "anonymous:p3-denied", "what is 5 times 3?", store=store, llm=llm
    )
    assert _last_assistant(state) == "I don't have a multiply tool, sorry."

    tool_msgs = [
        m for m in llm.captured_prompts[1] if isinstance(m, ToolMessage)
    ]
    assert "ERROR" in tool_msgs[0].content
    assert "default deny" in tool_msgs[0].content


async def test_history_included_across_turns(store):
    """TC-22: turn 2 prompt contains turn 1 conversation (session memory)."""
    thread = "anonymous:p3-memory"
    await run_turn(
        thread, "my favorite number is 42", store=store,
        llm=FakeLLM([answer("Noted: 42.")]),
    )

    llm2 = FakeLLM([answer("Your favorite number is 42.")])
    state = await run_turn(
        thread, "what is my favorite number?", store=store, llm=llm2
    )
    assert _last_assistant(state) == "Your favorite number is 42."
    assert state["turn_count"] == 2

    prompt_text = " ".join(str(m.content) for m in llm2.captured_prompts[0])
    assert "my favorite number is 42" in prompt_text
    assert "Noted: 42." in prompt_text
