"""format_answer node: produce the final user-facing response.

Three paths:
- clarification (Phase 5): low-confidence resolution — ask, don't guess
- pass-through (Phase 3): agent_think produced the answer
- fallback (Phase 3): iteration cap hit with evidence but no answer

Structured findings arrive with the OCP profile in Phase 7.
"""

import logging

from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState

logger = logging.getLogger(__name__)


def _clarification_question(state: AgentState) -> str:
    hints = state["resolution_hints"]
    if hints:
        options = "; ".join(
            f"{h['entity']['type']} {h['entity']['name']} "
            f"(from turn {h['entity']['last_mentioned_turn']})"
            for h in hints
        )
        return (
            "I want to make sure I use the right one. You could mean: "
            f"{options}. Which one should I use?"
        )
    return (
        "You referred to a previous result, but I don't have a matching one "
        "in this session's memory. Could you repeat the specific value or "
        "question you mean?"
    )


async def format_answer(state: AgentState, config: RunnableConfig) -> AgentState:
    if state["status"] == "clarifying":
        state["final_answer"] = _clarification_question(state)
        logger.info("format_answer: clarification question issued")
        return state

    if state["final_answer"] is None:
        evidence = state["evidence_this_turn"]
        if evidence:
            summaries = [
                f"{e['tool']} -> {e['output'] if e['ok'] else 'error: ' + str(e['error'])}"
                for e in evidence
            ]
            state["final_answer"] = (
                "I hit the tool-call limit before finishing. "
                "Evidence gathered so far: " + "; ".join(summaries)
            )
            logger.warning("format_answer: iteration cap fallback used")
        else:
            state["final_answer"] = (
                "I could not produce an answer for that question."
            )
    state["status"] = "done"
    return state
