"""TC-23/TC-24: MathFactExtractor and memory merge behavior."""

from app import config as app_config
from app.agent.fact_extractor import MathFactExtractor, apply_memory
from app.agent.state import Entity, create_initial_state


def _evidence(output, tool="mock-math:add", a=5.0, b=3.0, ok=True):
    return {
        "tool": tool, "args": {"a": a, "b": b}, "call_id": "c1",
        "ok": ok, "output": output, "error": None if ok else "boom",
    }


def test_extracts_facts_and_entities_from_success():
    extractor = MathFactExtractor()
    facts, entities = extractor.extract([_evidence(8)], turn=1)
    assert facts[0]["subject"] == "8"
    assert facts[0]["subject_type"] == "result"
    assert facts[0]["value"] == "add(a=5, b=3)"
    assert facts[0]["source"] == "mock-math:add"
    assert facts[0]["turn"] == 1
    assert entities[0] == Entity(
        type="result", name="8", namespace=None, last_mentioned_turn=1
    )


def test_skips_failed_evidence():
    extractor = MathFactExtractor()
    facts, entities = extractor.extract([_evidence(None, ok=False)], turn=1)
    assert facts == [] and entities == []


def test_apply_memory_newest_subject_first_and_dedupe():
    state = create_initial_state()
    extractor = MathFactExtractor()

    facts, entities = extractor.extract([_evidence(8)], turn=1)
    apply_memory(state, facts, entities)
    facts, entities = extractor.extract(
        [_evidence(6, tool="mock-math:subtract", a=8.0, b=2.0)], turn=2
    )
    apply_memory(state, facts, entities)

    assert [s["name"] for s in state["active_subjects"]] == ["6", "8"]
    assert len(state["facts"]) == 2

    # Same value again -> deduped, moved to front with updated turn
    facts, entities = extractor.extract([_evidence(8, a=4.0, b=4.0)], turn=3)
    apply_memory(state, facts, entities)
    assert [s["name"] for s in state["active_subjects"]] == ["8", "6"]
    assert state["active_subjects"][0]["last_mentioned_turn"] == 3


def test_memory_limits_enforced(monkeypatch):
    monkeypatch.setattr(app_config, "FACTS_MAX", 3)
    monkeypatch.setattr(app_config, "ACTIVE_SUBJECTS_MAX", 2)
    state = create_initial_state()
    extractor = MathFactExtractor()

    for turn, value in enumerate([1, 2, 3, 4, 5], start=1):
        facts, entities = extractor.extract([_evidence(value)], turn=turn)
        apply_memory(state, facts, entities)

    assert len(state["facts"]) == 3
    assert [f["subject"] for f in state["facts"]] == ["3", "4", "5"]  # oldest dropped
    assert [s["name"] for s in state["active_subjects"]] == ["5", "4"]
