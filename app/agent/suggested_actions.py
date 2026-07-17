"""Suggested UI actions: ranked operator leftovers (generic policy).

Read-only investigation is executed by the agent via MCP. Copy cards follow a
single ranking policy for all playbooks/symptoms (not case-specific):

1. Playbook remediations the operator must perform (writes / restarts) — first.
2. Failed/blocked tool `oc` fallbacks — only when step (1) produced nothing,
   so a failed secondary tool cannot outrank a clear remediation.
"""

from __future__ import annotations

import re
from typing import Callable

from app.agent.playbooks import PlaybookEntry, match_playbooks
from app.agent.report_format import facts_for_playbooks, is_ocp_profile
from app.agent.state import AgentState, Fact, SuggestedAction

_OPERATOR_RISK = "operator"
_READ_ONLY_RISK = "read-only"

_ONLY_APP = re.compile(
    r"Investigate ONLY app ['\"]([a-z0-9][a-z0-9-]{1,63})['\"]",
    re.I,
)
_APP_IN_QUESTION = re.compile(
    r"(?:app|application|deployment|service|route)\s+['\"]?([a-z0-9][a-z0-9-]{1,63})",
    re.I,
)
_LABEL_APP = re.compile(r"app=([a-z0-9][a-z0-9-]{1,63})", re.I)
# Dashboard / agent context: "Workload context: StatefulSet 0/0 ready"
_WORKLOAD_CTX = re.compile(
    r"Workload context:\s*(Deployment|StatefulSet|DeploymentConfig|DaemonSet)"
    r"\s+(\d+)/(\d+)\s+ready",
    re.I,
)
_WORKLOAD_KIND = re.compile(
    r"\b(StatefulSet|DeploymentConfig|DaemonSet|Deployment)\b",
    re.I,
)
_OC_SCALE_KIND = {
    "deployment": "deploy",
    "statefulset": "sts",
    "deploymentconfig": "dc",
}


def build_suggested_actions(state: AgentState, *, max_actions: int = 6) -> list[SuggestedAction]:
    if not is_ocp_profile():
        return []

    # D05 full mode: bind Copy cards to Diagnosis when complete
    from app.diagnostic.modes import engine_binds_verdict
    from app.diagnostic.runtime import diagnosis_from_state
    from app.diagnostic.scorer import complete_threshold

    if engine_binds_verdict():
        diagnosis = diagnosis_from_state(state)
        if (
            diagnosis
            and diagnosis.status == "complete"
            and diagnosis.confidence >= complete_threshold()
            and diagnosis.root_cause
            and diagnosis.root_cause != "healthy"
            and diagnosis.operator_actions
        ):
            actions: list[SuggestedAction] = []
            for act in diagnosis.operator_actions[:max_actions]:
                actions.append(
                    SuggestedAction(
                        action=act.action,
                        command=act.command,
                        reason=act.reason,
                        risk=act.risk or _OPERATOR_RISK,
                    )
                )
            return actions

    facts = facts_for_playbooks(state)
    app_name = _resolve_app_name(state)
    namespace, pod_name = _resolve_target(state, facts, app_name=app_name)
    if not namespace:
        return []

    entries = match_playbooks(facts)
    if app_name:
        entries = [e for e in entries if e.id != "healthy_no_failure"]

    actions: list[SuggestedAction] = []
    seen: set[str] = set()

    def add(action: SuggestedAction | None) -> bool:
        if action is None or action["command"] in seen:
            return len(actions) >= max_actions
        seen.add(action["command"])
        actions.append(action)
        return len(actions) >= max_actions

    # Priority 1 — playbook remediations (applies to any matched symptom/playbook)
    for entry in entries:
        for action in _operator_actions_for_entry(
            entry, namespace, pod_name, app_name, state
        ):
            if add(action):
                return actions

    # Priority 2 — tool failure leftovers only if we have no remediation cards.
    # Prevents a failed secondary read (e.g. resources_list) from replacing the
    # real next human step when a playbook already knows what to do.
    if actions:
        return actions

    for item in state.get("evidence_this_turn") or []:
        if item.get("ok"):
            continue
        err = str(item.get("error") or "")
        short = (item.get("tool") or "").split(":")[-1]
        if add(
            _blocked_tool_action(
                short, namespace, pod_name, app_name, err or "tool failed"
            )
        ):
            return actions

    return actions


def _blocked_tool_action(
    tool: str, ns: str, pod: str, app: str, reason: str
) -> SuggestedAction | None:
    builders: dict[str, Callable[[str, str, str], str | None]] = {
        "pods_list": lambda n, p, a: f"oc get pods -n {n}" + (f" -l app={a}" if a else ""),
        "pods_list_in_namespace": lambda n, p, a: f"oc get pods -n {n}"
        + (f" -l app={a}" if a else ""),
        "pods_get": lambda n, p, a: f"oc describe pod -n {n} {p}" if p else None,
        "pods_log": lambda n, p, a: f"oc logs -n {n} {p} --tail=50" if p else None,
        "events_list": lambda n, p, a: f"oc get events -n {n} --sort-by='.lastTimestamp'",
        "resources_list": lambda n, p, a: (
            f"oc get deploy,sts,rs,route,svc -n {n}" + (f" -l app={a}" if a else "")
        ),
    }
    builder = builders.get(tool)
    if not builder:
        return None
    command = builder(ns, pod, app)
    if not command:
        return None
    return SuggestedAction(
        action=f"Run manually ({tool})",
        command=command,
        reason=f"Agent could not run {tool}: {reason[:120]}",
        risk=_READ_ONLY_RISK,
    )


def _operator_actions_for_entry(
    entry: PlaybookEntry,
    ns: str,
    pod: str,
    app: str,
    state: AgentState,
) -> list[SuggestedAction]:
    """Copy cards for human-required remediations only (risk=operator).

    Keep this mapped from playbook ids generically — do not special-case apps.
    """
    target = app or (pod.rsplit("-", 2)[0] if pod and pod.count("-") >= 2 else pod)
    if entry.id == "no_pods_in_namespace" and target:
        return _scale_workload_action(entry.id, ns, target, state)
    if entry.id == "container_config_error" and target:
        label = app or target
        return [
            SuggestedAction(
                action="Recreate pods after config fix",
                command=f"oc delete pod -n {ns} -l app={label}",
                reason=(
                    f"{entry.id}: after fixing ConfigMap/Secret/env references, "
                    "recreate pods so the new config is applied"
                ),
                risk=_OPERATOR_RISK,
            )
        ]
    if entry.id == "crash_loop_backoff" and pod:
        return [
            SuggestedAction(
                action="Restart failing pod after fix",
                command=f"oc delete pod -n {ns} {pod}",
                reason=f"{entry.id}: force restart after application/config fix",
                risk=_OPERATOR_RISK,
            )
        ]
    if entry.id == "image_pull_backoff" and target:
        # Pull-secret / image fixes are writes; no safe generic read leftover here.
        return [
            SuggestedAction(
                action="Restart after image/pull-secret fix",
                command=f"oc delete pod -n {ns} -l app={app}" if app else f"oc delete pod -n {ns} {pod}",
                reason=(
                    f"{entry.id}: after correcting image or pull secret, "
                    "recreate pods to retry the pull"
                ),
                risk=_OPERATOR_RISK,
            )
        ]
    if entry.id == "app_unreachable_all_running" and target:
        return []  # out-of-band curl/browser — no single oc write; LLM text covers it
    return []


def _scale_workload_action(
    playbook_id: str, ns: str, target: str, state: AgentState
) -> list[SuggestedAction]:
    """Suggest scale only when replicas look scaled-to-zero, using real workload kind.

    Generic across Deployments/StatefulSets/DCs — never invent deploy/ when
    context says StatefulSet (or another kind).
    """
    kind, desired = _resolve_workload(state)
    if desired is not None and desired > 0:
        # Desired replicas already > 0: scaling will not create missing pods.
        return []
    if kind == "daemonset":
        return []
    if kind is None:
        # App-scoped investigates usually carry Workload context; without a kind,
        # do not guess Deployment (wrong for StatefulSet apps).
        if _resolve_app_name(state):
            return []
        kind = "deployment"
    oc_kind = _OC_SCALE_KIND.get(kind)
    if not oc_kind:
        return []
    return [
        SuggestedAction(
            action=f"Scale {kind} up",
            command=f"oc scale {oc_kind}/{target} -n {ns} --replicas=2",
            reason=f"{playbook_id}: restore replicas if scaled to zero",
            risk=_OPERATOR_RISK,
        )
    ]


def _resolve_workload(state: AgentState) -> tuple[str | None, int | None]:
    """Return (kind_lower, desired_replicas) from question/evidence when known."""
    question = state.get("current_question") or ""
    match = _WORKLOAD_CTX.search(question)
    if match:
        return match.group(1).lower(), int(match.group(3))

    for item in state.get("evidence_this_turn") or []:
        blob = f"{item.get('output') or ''}\n{item.get('error') or ''}"
        ctx = _WORKLOAD_CTX.search(blob)
        if ctx:
            return ctx.group(1).lower(), int(ctx.group(3))
        kind_match = _WORKLOAD_KIND.search(blob)
        if kind_match:
            return kind_match.group(1).lower(), None

    kind_match = _WORKLOAD_KIND.search(question)
    if kind_match:
        return kind_match.group(1).lower(), None
    return None, None


def _resolve_app_name(state: AgentState) -> str:
    question = state.get("current_question") or ""
    for pattern in (_ONLY_APP, _LABEL_APP, _APP_IN_QUESTION):
        match = pattern.search(question)
        if match:
            return match.group(1)
    for entity in state.get("active_subjects") or []:
        if entity.get("type") in {"deployment", "service", "route"}:
            return entity["name"]
    return ""


def _resolve_target(
    state: AgentState,
    facts: list[Fact],
    *,
    app_name: str = "",
) -> tuple[str, str]:
    from app import config as app_config

    default_ns = (
        app_config.WATCH_NAMESPACES[0] if len(app_config.WATCH_NAMESPACES) == 1 else ""
    )
    if not default_ns and app_config.WATCH_NAMESPACES:
        default_ns = app_config.WATCH_NAMESPACES[0]
    prefix = f"{app_name}-" if app_name else ""

    def _matches_app(pod_name: str) -> bool:
        if not app_name:
            return True
        return pod_name == app_name or pod_name.startswith(prefix)

    for fact in reversed(facts):
        if fact["key"] != "symptom" or fact["subject_type"] != "pod":
            continue
        ns, name = _split_subject(fact["subject"], default_ns)
        if ns and _matches_app(name):
            return ns, name

    for entity in state["active_subjects"]:
        if entity["type"] != "pod":
            continue
        if _matches_app(entity["name"]):
            return entity["namespace"] or default_ns, entity["name"]

    if not app_name:
        for fact in reversed(facts):
            if fact["key"] == "symptom" and fact["subject_type"] == "pod":
                ns, name = _split_subject(fact["subject"], default_ns)
                if ns:
                    return ns, name

    phase_candidates: list[tuple[str, str, str]] = []
    for fact in facts:
        if fact["subject_type"] != "pod" or fact["key"] != "phase":
            continue
        ns, name = _split_subject(fact["subject"], default_ns)
        if ns and name and _matches_app(name):
            phase_candidates.append((ns, name, fact["value"]))
    for ns, name, phase in reversed(phase_candidates):
        if phase not in {"Running", "Succeeded", "Completed"}:
            return ns, name
    if phase_candidates:
        ns, name, _ = phase_candidates[-1]
        return ns, name

    if fact_ns := _namespace_from_facts(facts):
        return fact_ns, ""

    q = state.get("current_question") or ""
    ns_match = re.search(r"namespace\s+['\"]?([a-z0-9][a-z0-9-]{1,62})", q, re.I)
    if ns_match:
        return ns_match.group(1), ""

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
