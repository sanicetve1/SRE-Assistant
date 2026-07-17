"""AgentState models per Architecture-nodes.md Section 6.

Session scope survives across user messages (persisted via checkpointer).
Run scope is reset at the start of every turn by ``reset_run_scope``.
"""

import logging
from typing import Any, TypedDict

from app.config import MESSAGES_RECENT_MAX

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1


class Entity(TypedDict):
    type: str  # "pod" | "deployment" | "namespace" | "service" | "result"
    name: str
    namespace: str | None
    last_mentioned_turn: int


class ResolutionHint(TypedDict):
    entity: Entity
    confidence: float  # 0.0-1.0
    reason: str  # "pronoun_this_pod" | "most_recent_failure" | "explicit_name"


class Fact(TypedDict):
    subject: str
    subject_type: str
    key: str
    value: str
    source: str  # tool that produced this, e.g. "ocp-mcp:pods_get"
    turn: int


class SuggestedAction(TypedDict):
    action: str
    command: str
    reason: str
    risk: str  # "read-only" in Phase 11


class Message(TypedDict, total=False):
    role: str  # "user" | "assistant"
    content: str
    turn: int
    # Optional: persisted with assistant replies so UI can restore Copy cards
    suggested_actions: list[SuggestedAction]


class AgentState(TypedDict):
    # Top-level metadata
    schema_version: int
    turn_count: int

    # Session scope — survives across turns
    messages_recent: list[Message]
    messages_summary: str | None
    active_subjects: list[Entity]
    facts: list[Fact]

    # Run scope — reset each turn
    current_question: str
    resolution_hints: list[ResolutionHint]
    resolution_confidence: float
    selected_tools: list[dict]
    pending_tool_calls: list[dict]
    evidence_this_turn: list[dict]
    iteration_count: int
    status: str  # "gathering" | "answering" | "clarifying" | "done"
    final_answer: str | None
    suggested_actions: list[SuggestedAction]
    # Diagnostic engine (D03+) — None when mode=off or skipped
    diagnosis: dict[str, Any] | None
    diagnosis_seed: dict[str, Any] | None
    diagnostic_probe_count: int


def create_initial_state() -> AgentState:
    """Fresh state for a brand-new session (turn_count starts at 0)."""
    return AgentState(
        schema_version=SCHEMA_VERSION,
        turn_count=0,
        messages_recent=[],
        messages_summary=None,
        active_subjects=[],
        facts=[],
        current_question="",
        resolution_hints=[],
        resolution_confidence=0.0,
        selected_tools=[],
        pending_tool_calls=[],
        evidence_this_turn=[],
        iteration_count=0,
        status="done",
        final_answer=None,
        suggested_actions=[],
        diagnosis=None,
        diagnosis_seed=None,
        diagnostic_probe_count=0,
    )


def reset_run_scope(state: AgentState) -> AgentState:
    """Clear run-scoped fields in place; session-scoped fields untouched."""
    state["current_question"] = ""
    state["resolution_hints"] = []
    state["resolution_confidence"] = 0.0
    state["selected_tools"] = []
    state["pending_tool_calls"] = []
    state["evidence_this_turn"] = []
    state["iteration_count"] = 0
    state["status"] = "done"
    state["final_answer"] = None
    state["suggested_actions"] = []
    state["diagnosis"] = None
    # Keep diagnosis_seed for the turn if set before graph run; cleared by caller
    state["diagnostic_probe_count"] = 0
    return state


def primary_subject(state: AgentState) -> Entity | None:
    """Most recently discussed subject, or None."""
    subjects = state["active_subjects"]
    return subjects[0] if subjects else None


def append_message(
    state: AgentState,
    role: str,
    content: str,
    max_messages: int | None = None,
    *,
    suggested_actions: list[SuggestedAction] | None = None,
) -> AgentState:
    """Append a message to messages_recent, enforcing the retention limit (FIFO)."""
    limit = max_messages if max_messages is not None else MESSAGES_RECENT_MAX
    msg: Message = Message(role=role, content=content, turn=state["turn_count"])
    if suggested_actions:
        msg["suggested_actions"] = list(suggested_actions)
    state["messages_recent"].append(msg)
    if len(state["messages_recent"]) > limit:
        dropped = len(state["messages_recent"]) - limit
        state["messages_recent"] = state["messages_recent"][dropped:]
        logger.warning(
            "messages_recent limit (%d) reached; dropped %d oldest message(s)",
            limit,
            dropped,
        )
    return state


def merge_loaded_state(loaded: dict[str, Any]) -> AgentState:
    """Build a full AgentState from a loaded checkpoint dict.

    Missing keys are filled from the initial state so older/partial
    checkpoints never produce KeyErrors.
    """
    state = create_initial_state()
    for key in state:
        if key in loaded:
            state[key] = loaded[key]  # type: ignore[literal-required]
    return state
