"""TC-25: reference resolution rules and confidence scoring."""

from app.agent.nodes.resolve_references import resolve
from app.agent.state import Entity


def _result(name: str, turn: int) -> Entity:
    return Entity(type="result", name=name, namespace=None, last_mentioned_turn=turn)


# newest first, matching active_subjects ordering
SUBJECTS = [_result("6", 2), _result("8", 1)]


def test_no_reference_words_means_nothing_to_resolve():
    hints, confidence = resolve("what is 5 plus 3?", SUBJECTS)
    assert hints == []
    assert confidence == 1.0


def test_that_resolves_to_most_recent_subject():
    hints, confidence = resolve("subtract 2 from that result", SUBJECTS)
    assert confidence == 0.9
    assert hints[0]["entity"]["name"] == "6"
    assert hints[0]["reason"] == "most_recent_subject"


def test_first_resolves_to_earliest_subject():
    hints, confidence = resolve("add 10 to the first result", SUBJECTS)
    assert confidence == 0.9
    assert hints[0]["entity"]["name"] == "8"
    assert hints[0]["reason"] == "ordinal_first"


def test_other_is_ambiguous_low_confidence():
    hints, confidence = resolve("what about the other result?", SUBJECTS)
    assert confidence == 0.5  # below the 0.6 threshold -> Phase 5 clarifies
    assert len(hints) == 2
    assert hints[0]["entity"]["name"] == "8"  # not the current subject


def test_reference_without_memory_is_low_confidence():
    hints, confidence = resolve("subtract 2 from that", [])
    assert hints == []
    assert confidence == 0.3


def test_list_pods_first_is_not_session_reference():
    """OCP investigation phrasing must not trigger clarification."""
    hints, confidence = resolve(
        "Is anything unhealthy in sanicetve1-dev? List pods first, then list events, then answer.",
        [],
    )
    assert hints == []
    assert confidence == 1.0
