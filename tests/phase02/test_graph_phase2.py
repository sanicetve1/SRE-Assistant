"""TC-14/TC-15/TC-16: end-to-end Phase 2 graph — tools, policy, persistence."""

from app.agent.graph import build_graph
from app.agent.orchestrator import run_turn
from app.agent.state import create_initial_state
from app.tools.policy import ToolPolicyEngine
from app.tools.providers.mock_math import MockMathProvider
from app.tools.registry import ProviderRegistry


async def test_math_command_executes_and_answers(store):
    state = await run_turn("anonymous:p2-e2e", "add 5 3", store=store)
    assert state["final_answer"] is None  # run scope reset after save
    assistant = [m for m in state["messages_recent"] if m["role"] == "assistant"]
    assert "add(5, 3) = 8" in assistant[-1]["content"]


async def test_selected_tools_and_evidence_recorded(store):
    """Invoke the graph directly (no orchestrator) to inspect pre-reset state."""
    graph = build_graph(store)

    # Capture state before save_session resets run scope by streaming node updates
    captured = {}
    input_state = create_initial_state()
    input_state["current_question"] = "subtract 10 4"
    async for chunk in graph.astream(
        input_state,
        config={"configurable": {"thread_id": "anonymous:p2-evidence"}},
        stream_mode="updates",
    ):
        captured.update(chunk)

    run_tools_state = captured["run_tools"]
    assert len(run_tools_state["selected_tools"]) == 2
    assert run_tools_state["evidence_this_turn"][0]["ok"] is True
    assert run_tools_state["evidence_this_turn"][0]["output"] == 6
    assert run_tools_state["final_answer"] == "subtract(10, 4) = 6"


async def test_non_command_still_echoes(store):
    state = await run_turn("anonymous:p2-echo", "which pod has failed?", store=store)
    assistant = [m for m in state["messages_recent"] if m["role"] == "assistant"]
    assert "received: which pod has failed?" in assistant[-1]["content"]


async def test_session_persists_across_tool_turns(store):
    thread = "anonymous:p2-multi"
    state1 = await run_turn(thread, "add 1 2", store=store)
    state2 = await run_turn(thread, "subtract 9 4", store=store)
    assert state2["turn_count"] == 2
    contents = [m["content"] for m in state2["messages_recent"]]
    assert any("add(1, 2) = 3" in c for c in contents)
    assert any("subtract(9, 4) = 5" in c for c in contents)
    assert state1["turn_count"] == 1


async def test_blocked_tool_is_reported_not_executed(store):
    """A pending call to a tool with no policy rule must be denied by run_tools."""
    # Policy with NO rules -> everything denied
    graph = build_graph(
        store,
        registry=ProviderRegistry([MockMathProvider()]),
        policy=ToolPolicyEngine(rules=[]),
    )
    input_state = create_initial_state()
    input_state["current_question"] = "add 5 3"

    result = await graph.ainvoke(
        input_state, config={"configurable": {"thread_id": "anonymous:p2-blocked"}}
    )
    assistant = [m for m in result["messages_recent"] if m["role"] == "assistant"]
    assert "blocked" in assistant[-1]["content"]
    assert "= 8" not in assistant[-1]["content"]
