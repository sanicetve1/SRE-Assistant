"""TC-34: node-update -> SSE event mapping (unit, no HTTP)."""

from app.agent.state import create_initial_state
from app.web.events import EventTracker, events_from_update, format_sse


def _state(**overrides):
    state = create_initial_state()
    state.update(overrides)
    return state


def test_agent_think_emits_thinking_and_tool_calls():
    state = _state(
        pending_tool_calls=[{"id": "c1", "tool": "mock-math:add", "args": {"a": 5, "b": 3}}]
    )
    events = events_from_update("agent_think", state, EventTracker())
    assert events[0] == ("thinking", {"iteration": 0})
    assert events[1] == ("tool_call", {"tool": "mock-math:add", "args": {"a": 5, "b": 3}})


def test_run_tools_emits_only_new_evidence():
    tracker = EventTracker()
    ev1 = {"tool": "mock-math:add", "ok": True, "output": 8, "error": None}
    events = events_from_update("run_tools", _state(evidence_this_turn=[ev1]), tracker)
    assert events == [("evidence", {"tool": "mock-math:add", "ok": True, "summary": "8"})]

    # Second round: same list grew by one; only the new item is emitted
    ev2 = {"tool": "mock-math:subtract", "ok": False, "output": None, "error": "denied"}
    events = events_from_update(
        "run_tools", _state(evidence_this_turn=[ev1, ev2]), tracker
    )
    assert len(events) == 1
    assert events[0][1]["summary"] == "error: denied"


def test_format_answer_maps_to_answer_or_clarification():
    tracker = EventTracker()
    events = events_from_update(
        "format_answer", _state(final_answer="It is 8.", status="answering"), tracker
    )
    assert events == [
        (
            "answer",
            {
                "text": "It is 8.",
                "suggested_actions": [],
                "diagnosis": None,
            },
        )
    ]
    assert tracker.answered

    hints = [
        {
            "entity": {"type": "result", "name": "8", "namespace": None, "last_mentioned_turn": 1},
            "confidence": 0.5,
            "reason": "other_than_current",
        }
    ]
    events = events_from_update(
        "format_answer",
        _state(final_answer="Which one?", status="clarifying", resolution_hints=hints),
        EventTracker(),
    )
    assert events[0][0] == "clarification"
    assert events[0][1]["question"] == "Which one?"
    assert events[0][1]["candidates"] == [{"type": "result", "name": "8", "turn": 1}]


def test_save_session_emits_fallback_answer_and_done():
    tracker = EventTracker()  # answered=False -> deterministic mode
    state = _state(
        turn_count=3,
        messages_recent=[
            {"role": "user", "content": "add 5 3", "turn": 3},
            {"role": "assistant", "content": "add(5, 3) = 8", "turn": 3},
        ],
    )
    events = events_from_update("save_session", state, tracker)
    assert events[0] == ("answer", {"text": "add(5, 3) = 8", "suggested_actions": []})
    assert events[1] == ("done", {"turn_count": 3})

    # LLM mode: format_answer already answered -> only done
    tracker2 = EventTracker()
    tracker2.answered = True
    events = events_from_update("save_session", state, tracker2)
    assert events == [("done", {"turn_count": 3})]


def test_silent_nodes_emit_nothing():
    for node in ("load_session", "resolve_references", "select_tools", "parse_command"):
        assert events_from_update(node, _state(), EventTracker()) == []


def test_sse_wire_format():
    line = format_sse("answer", {"text": "hi"})
    assert line == 'event: answer\ndata: {"text": "hi"}\n\n'
