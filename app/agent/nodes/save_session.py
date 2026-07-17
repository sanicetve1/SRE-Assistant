"""save_session node: extract facts, append turn messages, persist checkpoint."""

import logging

from langchain_core.runnables import RunnableConfig

from app.agent.fact_extractor import FactExtractor, apply_memory
from app.agent.session_store import SessionStore
from app.agent.state import AgentState, append_message, reset_run_scope

logger = logging.getLogger(__name__)


def make_save_session(store: SessionStore, fact_extractor: FactExtractor | None = None):
    """Build the save_session node bound to a SessionStore and FactExtractor."""

    async def save_session(state: AgentState, config: RunnableConfig) -> AgentState:
        thread_id = config["configurable"]["thread_id"]

        # Deterministic mode has no format_answer — echo as fallback.
        assistant_reply = (
            state["final_answer"]
            or f"[no-llm] received: {state['current_question']}"
        )

        append_message(state, role="user", content=state["current_question"])
        # Persist copy-command cards on the assistant message before run-scope reset
        # clears state["suggested_actions"] (otherwise UI loses them on reload/tab sync).
        append_message(
            state,
            role="assistant",
            content=assistant_reply,
            suggested_actions=state.get("suggested_actions") or None,
        )

        # Phase 4: structured session memory from this turn's tool evidence
        if fact_extractor is not None and state["evidence_this_turn"]:
            new_facts, new_entities = fact_extractor.extract(
                state["evidence_this_turn"], state["turn_count"]
            )
            apply_memory(state, new_facts, new_entities)
            if new_facts:
                logger.info(
                    "save_session: extracted %d fact(s), %d subject(s)",
                    len(new_facts),
                    len(new_entities),
                )

        reset_run_scope(state)
        await store.save(thread_id, state)
        logger.info(
            "save_session: persisted thread %s at turn %d",
            thread_id,
            state["turn_count"],
        )
        return state

    return save_session
