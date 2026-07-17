"""load_session node: restore prior session state, migrate, start a new turn."""

import logging

from langchain_core.runnables import RunnableConfig

from app.agent.migrate import migrate_state
from app.agent.session_store import SessionStore
from app.agent.state import AgentState, create_initial_state, reset_run_scope

logger = logging.getLogger(__name__)


def make_load_session(store: SessionStore):
    """Build the load_session node bound to a SessionStore."""

    async def load_session(state: AgentState, config: RunnableConfig) -> AgentState:
        thread_id = config["configurable"]["thread_id"]
        user_message = state["current_question"]

        loaded = await store.load(thread_id)
        if loaded is None:
            session = create_initial_state()
            logger.info("load_session: new session for thread %s", thread_id)
        else:
            session = migrate_state(loaded)
            logger.info(
                "load_session: restored thread %s at turn %d",
                thread_id,
                session["turn_count"],
            )

        reset_run_scope(session)
        session["turn_count"] += 1
        session["current_question"] = user_message
        session["status"] = "gathering"
        # D06: preserve dashboard seed from the invoke payload
        seed = state.get("diagnosis_seed")
        session["diagnosis_seed"] = seed if isinstance(seed, dict) else None
        session["diagnostic_probe_count"] = 0
        return session

    return load_session
