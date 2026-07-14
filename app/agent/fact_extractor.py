"""FactExtractor contract per Architecture-nodes.md Section 6.1.

Rules-first extraction of structured session memory (facts + active_subjects)
from tool evidence. The interface is permanent; only the profile changes:
'math' validates the mechanism in Phases 4-6, 'ocp' arrives in Phase 7.
"""

import json
import logging
from typing import Any, Protocol

from app import config as app_config
from app.agent.state import AgentState, Entity, Fact

logger = logging.getLogger(__name__)

_FAILING_PHASES = {"Failed", "Pending", "Unknown"}
_FAILING_REASONS = {"CrashLoopBackOff", "Error", "ImagePullBackOff", "OOMKilled"}


class FactExtractor(Protocol):
    def extract(
        self, evidence: list[dict], turn: int
    ) -> tuple[list[Fact], list[Entity]]:
        """Return (new_facts, new_entities) from one turn's tool evidence."""
        ...


class MathFactExtractor:
    """Math profile: every successful tool result becomes a 'result' entity
    plus a fact recording how it was computed.
    """

    profile = "math"

    def extract(
        self, evidence: list[dict], turn: int
    ) -> tuple[list[Fact], list[Entity]]:
        facts: list[Fact] = []
        entities: list[Entity] = []
        for item in evidence:
            if not item.get("ok"):
                continue
            value = str(item["output"])
            args = item.get("args", {})
            operation = item["tool"].split(":", 1)[-1]
            facts.append(
                Fact(
                    subject=value,
                    subject_type="result",
                    key="computed_by",
                    value=f"{operation}(a={_fmt(args.get('a'))}, b={_fmt(args.get('b'))})",
                    source=item["tool"],
                    turn=turn,
                )
            )
            entities.append(
                Entity(
                    type="result",
                    name=value,
                    namespace=None,
                    last_mentioned_turn=turn,
                )
            )
        return facts, entities


class OCPFactExtractor:
    """OCP profile: extract pods, memory limits, and events from MCP tool output."""

    profile = "ocp"

    def extract(
        self, evidence: list[dict], turn: int
    ) -> tuple[list[Fact], list[Entity]]:
        facts: list[Fact] = []
        entities: list[Entity] = []
        for item in evidence:
            if not item.get("ok"):
                continue
            tool = item["tool"].split(":", 1)[-1]
            output = item["output"]
            if tool == "pods_get":
                facts.extend(_extract_pod_facts(output, item["tool"], turn))
                entities.extend(_extract_pod_entities(output, turn, include_all=True))
            elif tool == "pods_list":
                facts.extend(_extract_pod_facts(output, item["tool"], turn))
                entities.extend(_extract_pod_entities(output, turn, include_all=False))
            elif tool == "events_list":
                facts.extend(_extract_event_facts(output, item["tool"], turn))
        return facts, entities


def _extract_pod_entities(output: Any, turn: int, include_all: bool = False) -> list[Entity]:
    entities: list[Entity] = []
    for pod in _iter_pods(output):
        name, ns = _pod_identity(pod)
        if not name:
            continue
        if include_all or _pod_is_notable(pod):
            entities.append(
                Entity(type="pod", name=name, namespace=ns, last_mentioned_turn=turn)
            )
    return entities


def _extract_pod_facts(output: Any, source: str, turn: int) -> list[Fact]:
    facts: list[Fact] = []
    for pod in _iter_pods(output):
        name, ns = _pod_identity(pod)
        if not name:
            continue
        subject = f"{ns}/{name}" if ns else name
        phase = _pod_phase(pod)
        if phase:
            facts.append(
                Fact(
                    subject=subject,
                    subject_type="pod",
                    key="phase",
                    value=phase,
                    source=source,
                    turn=turn,
                )
            )
        for key, value in _pod_resource_facts(pod).items():
            facts.append(
                Fact(
                    subject=subject,
                    subject_type="pod",
                    key=key,
                    value=value,
                    source=source,
                    turn=turn,
                )
            )
    return facts


def _extract_event_facts(output: Any, source: str, turn: int) -> list[Fact]:
    facts: list[Fact] = []
    for event in _iter_events(output):
        reason = event.get("reason") or event.get("message", "")[:80]
        involved = event.get("involvedObject", {})
        name = involved.get("name", "unknown")
        ns = involved.get("namespace")
        subject = f"{ns}/{name}" if ns else name
        if reason:
            facts.append(
                Fact(
                    subject=subject,
                    subject_type="event",
                    key="event",
                    value=str(reason),
                    source=source,
                    turn=turn,
                )
            )
    return facts


def _iter_pods(output: Any) -> list[dict]:
    data = _as_data(output)
    if isinstance(data, dict):
        if "items" in data:
            return [p for p in data["items"] if isinstance(p, dict)]
        if "metadata" in data and "status" in data:
            return [data]
    if isinstance(data, list):
        return [p for p in data if isinstance(p, dict)]
    return []


def _iter_events(output: Any) -> list[dict]:
    data = _as_data(output)
    if isinstance(data, dict) and "items" in data:
        return [e for e in data["items"] if isinstance(e, dict)]
    if isinstance(data, list):
        return [e for e in data if isinstance(e, dict)]
    return []


def _as_data(output: Any) -> Any:
    if isinstance(output, str):
        try:
            return json.loads(output)
        except json.JSONDecodeError:
            return output
    return output


def _pod_identity(pod: dict) -> tuple[str, str | None]:
    meta = pod.get("metadata", {})
    return meta.get("name", ""), meta.get("namespace")


def _pod_phase(pod: dict) -> str:
    return pod.get("status", {}).get("phase", "")


def _pod_is_notable(pod: dict) -> bool:
    phase = _pod_phase(pod)
    if phase in _FAILING_PHASES:
        return True
    for cs in pod.get("status", {}).get("containerStatuses", []):
        state = cs.get("state", {})
        waiting = state.get("waiting", {})
        if waiting.get("reason") in _FAILING_REASONS:
            return True
        terminated = state.get("terminated", {})
        if terminated.get("reason") in _FAILING_REASONS:
            return True
    return phase and phase != "Running"


def _pod_resource_facts(pod: dict) -> dict[str, str]:
    facts: dict[str, str] = {}
    containers = pod.get("spec", {}).get("containers", [])
    if not containers:
        return facts
    resources = containers[0].get("resources", {})
    requests = resources.get("requests", {})
    limits = resources.get("limits", {})
    if "memory" in requests:
        facts["memory_request"] = requests["memory"]
    if "memory" in limits:
        facts["memory_limit"] = limits["memory"]
    if "cpu" in requests:
        facts["cpu_request"] = requests["cpu"]
    return facts


def build_fact_extractor() -> FactExtractor:
    profiles: dict[str, type] = {
        "math": MathFactExtractor,
        "ocp": OCPFactExtractor,
    }
    profile = app_config.FACT_EXTRACTOR_PROFILE
    if profile not in profiles:
        raise ValueError(f"Unknown FACT_EXTRACTOR_PROFILE '{profile}'")
    return profiles[profile]()


def apply_memory(
    state: AgentState, new_facts: list[Fact], new_entities: list[Entity]
) -> AgentState:
    """Merge extracted memory into session scope, enforcing limits.

    - facts: append-only, FIFO-capped at FACTS_MAX
    - active_subjects: most recent first, deduped on (type, name),
      FIFO-capped at ACTIVE_SUBJECTS_MAX
    """
    if new_facts:
        state["facts"].extend(new_facts)
        overflow = len(state["facts"]) - app_config.FACTS_MAX
        if overflow > 0:
            state["facts"] = state["facts"][overflow:]
            logger.warning("facts limit reached; dropped %d oldest fact(s)", overflow)

    for entity in new_entities:
        state["active_subjects"] = [
            s
            for s in state["active_subjects"]
            if not (s["type"] == entity["type"] and s["name"] == entity["name"])
        ]
        state["active_subjects"].insert(0, entity)
    if len(state["active_subjects"]) > app_config.ACTIVE_SUBJECTS_MAX:
        state["active_subjects"] = state["active_subjects"][
            : app_config.ACTIVE_SUBJECTS_MAX
        ]

    return state


def _fmt(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
