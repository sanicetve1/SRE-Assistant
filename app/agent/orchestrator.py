"""Thin wrapper around the graph: one call per user turn."""

from app.agent.graph import build_graph
from app.agent.session_store import SessionStore, SqliteSessionStore
from app.agent.state import AgentState, create_initial_state


async def run_turn(
    thread_id: str,
    user_message: str,
    store: SessionStore | None = None,
    llm=None,
    diagnosis_seed: dict | None = None,
) -> AgentState:
    """Run one conversation turn through the current-phase graph.

    Session persistence is handled by load_session/save_session via the store,
    so each invocation only needs the incoming user message. ``llm`` is
    injectable for tests; None auto-selects based on configuration.
    """
    store = store or SqliteSessionStore()
    graph = build_graph(store, llm=llm)

    input_state = create_initial_state()
    input_state["current_question"] = user_message
    if diagnosis_seed:
        input_state["diagnosis_seed"] = diagnosis_seed

    result = await graph.ainvoke(
        input_state,
        config={"configurable": {"thread_id": thread_id}},
    )
    return result
