"""Phase 11 — deterministic suggested oc commands from playbooks and session context."""

from typing import Callable

from app.agent.playbooks import PlaybookEntry, match_playbooks
from app.agent.report_format import facts_for_playbooks, is_ocp_profile
from app.agent.state import AgentState, Entity, Fact, SuggestedAction

_READ_ONLY_RISK = "read-only"

_ACTION_LABELS: dict[str, str] = {
    "pods_log": "Tail pod logs",
    "pods_get": "Describe pod",
    "events_list": "List namespace events",
    "pods_list": "List pods",
    "resources_list": "List routes and services",
}


def build_suggested_actions(state: AgentState, *, max_actions: int = 6) -> list[SuggestedAction]:
    """Generate copy-paste oc commands from playbooks, facts, and active subjects."""
    if not is_ocp_profile():
        return []

    if not state["evidence_this_turn"] and not state["facts"]:
        return []

    facts = facts_for_playbooks(state)
    entries = match_playbooks(facts)
    if not entries:
        return []

    namespace, pod_name = _resolve_target(state, facts)
    if not namespace:
        return []

    actions: list[SuggestedAction] = []
    seen_commands: set[str] = set()

    for entry in entries:
        for tool in entry.next_tools:
            action = _action_for_tool(tool, entry, namespace, pod_name)
            if action is None or action["command"] in seen_commands:
                continue
            seen_commands.add(action["command"])
            actions.append(action)
            if len(actions) >= max_actions:
                return actions

    return actions


def _resolve_target(state: AgentState, facts: list[Fact]) -> tuple[str, str]:
    from app import config as app_config

    default_ns = (
        app_config.WATCH_NAMESPACES[0] if len(app_config.WATCH_NAMESPACES) == 1 else ""
    )

    for fact in reversed(facts):
        if fact["key"] == "symptom" and fact["subject_type"] == "pod":
            ns, name = _split_subject(fact["subject"], default_ns)
            if ns:
                return ns, name

    for entity in state["active_subjects"]:
        if entity["type"] == "pod":
            return entity["namespace"] or default_ns, entity["name"]

    for fact in reversed(facts):
        if fact["subject_type"] == "pod" and fact["key"] == "phase":
            ns, name = _split_subject(fact["subject"], default_ns)
            if ns and name:
                return ns, name

    if fact_ns := _namespace_from_facts(facts):
        return fact_ns, ""

    return default_ns, ""


def _namespace_from_facts(facts: list[Fact]) -> str:
    for fact in facts:
        if fact["subject_type"] == "namespace":
            return fact["subject"]
        if "/" in fact["subject"]:
            return fact["subject"].split("/", 1)[0]
    return ""


def _split_subject(subject: str, default_ns: str) -> tuple[str, str]:
    if "/" in subject:
        ns, name = subject.split("/", 1)
        return ns, name
    return default_ns, subject


def _action_for_tool(
    tool: str,
    entry: PlaybookEntry,
    namespace: str,
    pod_name: str,
) -> SuggestedAction | None:
    builder = _COMMAND_BUILDERS.get(tool)
    if builder is None:
        return None
    command = builder(namespace, pod_name)
    if not command:
        return None
    return SuggestedAction(
        action=_ACTION_LABELS.get(tool, tool),
        command=command,
        reason=f"{entry.id}: {entry.explanation}",
        risk=_READ_ONLY_RISK,
    )


def _cmd_logs(ns: str, pod: str) -> str | None:
    if not pod:
        return None
    return f"oc logs -n {ns} {pod} --tail=50"


def _cmd_describe(ns: str, pod: str) -> str | None:
    if not pod:
        return None
    return f"oc describe pod -n {ns} {pod}"


def _cmd_events(ns: str, _pod: str) -> str | None:
    return f"oc get events -n {ns} --sort-by='.lastTimestamp'"


def _cmd_pods(ns: str, _pod: str) -> str | None:
    return f"oc get pods -n {ns}"


def _cmd_routes(ns: str, _pod: str) -> str | None:
    return f"oc get route,service -n {ns}"


_COMMAND_BUILDERS: dict[str, Callable[[str, str], str | None]] = {
    "pods_log": _cmd_logs,
    "pods_get": _cmd_describe,
    "events_list": _cmd_events,
    "pods_list": _cmd_pods,
    "resources_list": _cmd_routes,
}
