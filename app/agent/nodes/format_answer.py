"""format_answer node: produce the final user-facing response.

Three paths:
- clarification (Phase 5): low-confidence resolution — ask, don't guess
- pass-through (Phase 3): agent_think produced the answer
- fallback (Phase 3): iteration cap hit with evidence but no answer

Structured findings arrive with the OCP profile in Phase 7.
Diagnostic engine (D03+): shadow attaches diagnosis; full binds report/suggestions.
"""

import logging

from langchain_core.runnables import RunnableConfig

from app.agent.report_format import (
    apply_playbook_suggestions,
    facts_for_playbooks,
    is_ocp_profile,
    normalize_ocp_report,
    structure_iteration_fallback,
)
from app.agent.state import AgentState
from app.agent.suggested_actions import build_suggested_actions
from app.diagnostic.modes import engine_binds_verdict, engine_enabled
from app.diagnostic.report_bind import apply_diagnosis_report
from app.diagnostic.runtime import diagnosis_from_state, refresh_diagnosis
from app.diagnostic.scorer import complete_threshold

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
    state["suggested_actions"] = []

    if state["status"] == "clarifying":
        state["final_answer"] = _clarification_question(state)
        state["diagnosis"] = None
        logger.info("format_answer: clarification question issued")
        return state

    if state["final_answer"] is None:
        evidence = state["evidence_this_turn"]
        if evidence:
            if is_ocp_profile():
                state["final_answer"] = structure_iteration_fallback(evidence)
                playbook_facts = facts_for_playbooks(state)
                if playbook_facts:
                    state["final_answer"] = apply_playbook_suggestions(
                        state["final_answer"], playbook_facts
                    )
            else:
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
    elif is_ocp_profile():
        used_tools = bool(state["evidence_this_turn"])
        state["final_answer"] = normalize_ocp_report(
            state["final_answer"], used_tools=used_tools
        )
        playbook_facts = facts_for_playbooks(state)
        if playbook_facts:
            state["final_answer"] = apply_playbook_suggestions(
                state["final_answer"], playbook_facts
            )

    # D03+: attach diagnosis without changing answer unless full+complete
    if is_ocp_profile() and engine_enabled():
        refresh_diagnosis(state)
        diagnosis = diagnosis_from_state(state)
        if (
            engine_binds_verdict()
            and diagnosis is not None
            and diagnosis.status == "complete"
            and diagnosis.confidence >= complete_threshold()
            and diagnosis.root_cause
            and diagnosis.root_cause != "healthy"
        ):
            state["final_answer"] = apply_diagnosis_report(
                state["final_answer"] or "", diagnosis
            )
            logger.info(
                "format_answer: bound report to diagnosis cause=%s",
                diagnosis.root_cause,
            )
    elif not engine_enabled():
        state["diagnosis"] = None

    if is_ocp_profile() and state["status"] != "clarifying":
        state["suggested_actions"] = build_suggested_actions(state)

    state["status"] = "done"
    return state
