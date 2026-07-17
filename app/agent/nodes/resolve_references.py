"""resolve_references node: rules-first resolution of references like
"that", "it", "the first result" against active_subjects.

Outputs hints, never truth — agent_think receives them as context and the
policy/tool layer still validates everything. Confidence below
RESOLUTION_CONFIDENCE_THRESHOLD routes to clarification from Phase 5;
in Phase 4 the hints simply flow to the LLM.
"""

import logging
import re

from langchain_core.runnables import RunnableConfig

from app import config as app_config
from app.agent.state import AgentState, Entity, ResolutionHint

logger = logging.getLogger(__name__)

_REFERENCE_RE = re.compile(
    r"\b(that|this|it|its|previous|last|earlier|former|other|first)\b", re.IGNORECASE
)
# "List pods first, then events" is sequencing — not "the first result".
_INSTRUCTIONAL_FIRST_RE = re.compile(
    r"(?:"
    r"\b(?:list|check|get|show|fetch|run|call)\s+\w+(?:\s+\w+)*\s+first\b"
    r"|\bfirst\s*,\s*then\b"
    r"|\bpods?\s+first\b"
    r")",
    re.IGNORECASE,
)
# Dashboard / SRE phrasing — not session pronouns.
_FALSE_THIS_RE = re.compile(
    r"\bthis\s+(app|application|namespace|service|route|deployment|pod|workload|cluster)\b",
    re.IGNORECASE,
)
_FALSE_OTHER_RE = re.compile(
    r"\bother\s+(apps?|applications?|workloads?|pods?|services?|namespaces?)\b",
    re.IGNORECASE,
)
# Explicit subject already named — no session memory resolution needed.
_EXPLICIT_SUBJECT_RE = re.compile(
    r"(?:"
    r"Investigate\s+ONLY\s+app\s+['\"][^'\"]+['\"]"
    r"|\bapp=([a-z0-9][a-z0-9-]{1,62})"
    r"|\b(?:pod|deployment|service|route)\s+['\"]?[a-z0-9][a-z0-9-]{1,62}"
    r")",
    re.IGNORECASE,
)


def _reference_words(question: str) -> set[str]:
    words = {m.lower() for m in _REFERENCE_RE.findall(question)}
    if "first" in words and _INSTRUCTIONAL_FIRST_RE.search(question):
        words.discard("first")
    # "other apps" is SRE scoping language, never "the other math result"
    if "other" in words and _FALSE_OTHER_RE.search(question):
        residual = _FALSE_OTHER_RE.sub(" ", question)
        if not re.search(r"\bother\b", residual, re.IGNORECASE):
            words.discard("other")
    # "this app" only ignored when the app is already named explicitly
    if (
        "this" in words
        and _has_explicit_subject(question)
        and _FALSE_THIS_RE.search(question)
    ):
        residual = _FALSE_THIS_RE.sub(" ", question)
        if not re.search(r"\bthis\b", residual, re.IGNORECASE):
            words.discard("this")
    return words


def _has_explicit_subject(question: str) -> bool:
    return bool(_EXPLICIT_SUBJECT_RE.search(question))


def _hint(entity: Entity, confidence: float, reason: str) -> ResolutionHint:
    return ResolutionHint(entity=entity, confidence=confidence, reason=reason)


def resolve(question: str, subjects: list[Entity]) -> tuple[list[ResolutionHint], float]:
    """Pure resolution logic. Returns (hints, confidence).

    confidence 1.0 = nothing to resolve; < threshold = ambiguous/unresolvable.
    """
    # Dashboard investigate cards already name the app — never ask for clarification.
    if _has_explicit_subject(question):
        return [], 1.0

    words = _reference_words(question)
    if not words:
        return [], 1.0

    if not subjects:
        # A reference with no session memory to resolve against
        return [], 0.3

    hints: list[ResolutionHint]
    if "first" in words:
        earliest = min(subjects, key=lambda s: s["last_mentioned_turn"])
        hints = [_hint(earliest, 0.9, "ordinal_first")]
    elif "other" in words:
        if len(subjects) >= 2:
            # "the other one" — probably not the current subject, but ambiguous
            hints = [
                _hint(subjects[1], 0.5, "other_than_current"),
                _hint(subjects[0], 0.4, "current_subject"),
            ]
        else:
            hints = [_hint(subjects[0], 0.4, "only_known_subject")]
    else:
        hints = [_hint(subjects[0], 0.9, "most_recent_subject")]

    confidence = max(h["confidence"] for h in hints)
    return hints, confidence


async def resolve_references(state: AgentState, config: RunnableConfig) -> AgentState:
    hints, confidence = resolve(state["current_question"], state["active_subjects"])
    state["resolution_hints"] = hints
    state["resolution_confidence"] = confidence
    if confidence < app_config.RESOLUTION_CONFIDENCE_THRESHOLD:
        # Phase 5: too ambiguous to act on — route to clarification
        state["status"] = "clarifying"
        logger.info(
            "resolve_references: confidence %.2f below threshold %.2f -> clarify",
            confidence,
            app_config.RESOLUTION_CONFIDENCE_THRESHOLD,
        )
        return state
    if hints:
        logger.info(
            "resolve_references: %d hint(s), confidence=%.2f, top=%s %s",
            len(hints),
            confidence,
            hints[0]["entity"]["type"],
            hints[0]["entity"]["name"],
        )
    else:
        logger.info("resolve_references: no references (confidence=%.2f)", confidence)
    return state
