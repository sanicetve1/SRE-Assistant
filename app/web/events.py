"""SSE event mapping per Architecture-nodes.md Section 11.

Graph node updates (from ``graph.astream(stream_mode="updates")``) are
translated into the progressive event stream the UI renders:

    thinking      agent_think produced a reasoning step
    tool_call     agent_think requested a tool
    evidence      run_tools produced a result
    clarification format_answer asked a disambiguation question
    answer        final user-facing text
    done          turn persisted (terminal event, carries turn_count)
    error         any node raised
"""

import json

from app.agent.state import AgentState


def format_sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


class EventTracker:
    """Per-request cursor so accumulating state fields emit only new items."""

    def __init__(self) -> None:
        self.evidence_seen = 0
        self.answered = False


def events_from_update(
    node: str, state: AgentState, tracker: EventTracker
) -> list[tuple[str, dict]]:
    """Map one node update to zero or more (event, payload) tuples."""
    events: list[tuple[str, dict]] = []

    if node == "agent_think":
        events.append(("thinking", {"iteration": state["iteration_count"]}))
        for call in state["pending_tool_calls"]:
            events.append(("tool_call", {"tool": call["tool"], "args": call["args"]}))

    elif node == "run_tools":
        for item in state["evidence_this_turn"][tracker.evidence_seen:]:
            events.append(
                (
                    "evidence",
                    {
                        "tool": item["tool"],
                        "ok": item["ok"],
                        "summary": str(item["output"])
                        if item["ok"]
                        else f"error: {item['error']}",
                    },
                )
            )
        tracker.evidence_seen = len(state["evidence_this_turn"])

    elif node == "format_answer":
        if state["status"] == "clarifying":
            events.append(
                (
                    "clarification",
                    {
                        "question": state["final_answer"],
                        "candidates": [
                            {
                                "type": h["entity"]["type"],
                                "name": h["entity"]["name"],
                                "turn": h["entity"]["last_mentioned_turn"],
                            }
                            for h in state["resolution_hints"]
                        ],
                    },
                )
            )
        else:
            events.append(
                (
                    "answer",
                    {
                        "text": state["final_answer"],
                        "suggested_actions": state.get("suggested_actions") or [],
                        "diagnosis": state.get("diagnosis"),
                    },
                )
            )
        tracker.answered = True

    elif node == "save_session":
        if not tracker.answered:
            # Deterministic mode: run_tools -> save_session, no format_answer.
            assistant = [
                m for m in state["messages_recent"] if m["role"] == "assistant"
            ]
            if assistant:
                events.append(
                    (
                        "answer",
                        {
                            "text": assistant[-1]["content"],
                            "suggested_actions": state.get("suggested_actions") or [],
                        },
                    )
                )
            tracker.answered = True
        events.append(("done", {"turn_count": state["turn_count"]}))

    return events
