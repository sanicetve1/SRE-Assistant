"""Force read-tool investigation depth for the OCP SRE assistant.

The LLM often answers after one tool call and dumps oc homework for the
operator. This module turns pending playbook tools (and a bootstrap pods_list)
into concrete pending_tool_calls the graph will execute via MCP.
"""

from __future__ import annotations

import logging
import re
import uuid

from app import config as app_config
from app.agent.playbook_hints import (
    pending_playbook_tools,
    tools_attempted_this_turn,
    tools_run_this_turn,
)
from app.agent.report_format import facts_for_playbooks, is_ocp_profile
from app.agent.state import AgentState
from app.tools.registry import SEPARATOR

logger = logging.getLogger(__name__)

_INVESTIGATE_RE = re.compile(
    r"\b(investigate|unhealthy|failing|broken|crash|error|what'?s wrong|"
    r"troubleshoot|debug|not reachable|down|pending|backoff)\b",
    re.I,
)
_NS_RE = re.compile(r"\bnamespace\s+['\"]?([a-z0-9][a-z0-9-]{1,62})", re.I)
_APP_RE = re.compile(
    r"(?:ONLY app|app|application|deployment)\s+['\"]([a-z0-9][a-z0-9-]{1,62})['\"]",
    re.I,
)
_LABEL_APP_RE = re.compile(r"app=([a-z0-9][a-z0-9-]{1,62})", re.I)


def maybe_force_tool_gathering(state: AgentState) -> bool:
    """If the model tried to answer early, queue the next required read tool.

    Returns True when pending_tool_calls were set (caller should gather).
    """
    if not is_ocp_profile():
        return False
    if state.get("status") == "clarifying":
        return False
    if state["iteration_count"] >= app_config.MAX_TOOL_ITERATIONS:
        return False

    # D04: engine-owned probe when mode is gather/full
    from app.diagnostic.modes import engine_steers_gather

    if engine_steers_gather():
        forced = _force_engine_probe(state)
        if forced:
            return True
        from app.diagnostic.runtime import diagnosis_from_state

        diagnosis = diagnosis_from_state(state)
        if diagnosis is not None and diagnosis.status in {
            "complete",
            "inconclusive",
        }:
            # Engine finished scoring — do not layer legacy playbook forces
            return False
        # No diagnosis yet (e.g. missing app/ns) — fall through to legacy

    next_tool = _next_forced_tool(state)
    if not next_tool:
        return False

    short_name, args = next_tool
    qualified = _qualified_name(short_name, state)
    if not qualified:
        return False

    state["pending_tool_calls"] = [
        {
            "id": f"call_{uuid.uuid4().hex[:8]}",
            "tool": qualified,
            "args": args,
        }
    ]
    state["final_answer"] = None
    state["status"] = "gathering"
    logger.info(
        "investigation: forcing tool %s args=%s (iteration %d)",
        qualified,
        args,
        state["iteration_count"],
    )
    return True


def _force_engine_probe(state: AgentState) -> bool:
    """Queue Diagnosis.next_probe when status is needs_probe."""
    from app.diagnostic.runtime import refresh_diagnosis, diagnosis_from_state

    max_probes = int(getattr(app_config, "DIAGNOSTIC_MAX_PROBES", 5))
    count = int(state.get("diagnostic_probe_count") or 0)
    if count >= max_probes:
        return False

    diagnosis = refresh_diagnosis(state)
    if diagnosis is None:
        return False
    if diagnosis.status != "needs_probe" or not diagnosis.next_probe:
        return False

    short = diagnosis.next_probe.tool
    args = dict(diagnosis.next_probe.args or {})
    # Avoid re-forcing identical failed attempts
    attempted = tools_attempted_this_turn(state.get("evidence_this_turn") or [])
    if short in attempted or short.replace("pods_list", "pods_list") in attempted:
        # Allow events_list after pods_list etc.; only skip if same short already tried
        if short in attempted:
            return False

    qualified = _qualified_name(short, state)
    if not qualified:
        return False

    state["pending_tool_calls"] = [
        {
            "id": f"call_{uuid.uuid4().hex[:8]}",
            "tool": qualified,
            "args": args,
        }
    ]
    state["final_answer"] = None
    state["status"] = "gathering"
    state["diagnostic_probe_count"] = count + 1
    logger.info(
        "investigation: engine probe %s args=%s (probe %d)",
        qualified,
        args,
        state["diagnostic_probe_count"],
    )
    return True


def _next_forced_tool(state: AgentState) -> tuple[str, dict] | None:
    evidence = state["evidence_this_turn"]
    run = tools_run_this_turn(evidence)
    ns = _resolve_namespace(state)
    app = _resolve_app(state)
    pod = _resolve_pod(state, app)
    question = state.get("current_question") or ""
    investigate = _looks_like_investigation(question)

    # Bootstrap: investigation question with no successful tools yet
    if not evidence and investigate:
        if "pods_list" not in run:
            return "pods_list", _pods_list_args(ns)

    if not evidence:
        return None

    facts = facts_for_playbooks(state)
    from app.agent.playbooks import match_playbooks

    matched = match_playbooks(facts)
    high_severity = any(entry.severity == "high" for entry in matched)
    # Do not force deep chains on casual follow-ups (e.g. "memory request for this pod")
    if not investigate and not high_severity:
        return None

    # Count attempts so a blocked/failed tool is not re-forced forever
    pending = pending_playbook_tools(
        facts, evidence, max_tools=1, require_success=False
    )
    if not pending:
        attempted = tools_attempted_this_turn(evidence)
        # Still force a second tool on investigate questions after only pods_list
        if (
            investigate
            and "pods_list" in (run | attempted)
            and "events_list" not in attempted
            and len(attempted) == 1
        ):
            return "events_list", {"namespace": ns} if ns else {}
        return None

    tool = pending[0]
    return tool, _args_for_tool(tool, state, ns=ns, app=app, pod=pod)


_WORKLOAD_KIND_RE = re.compile(
    r"\b(StatefulSet|DeploymentConfig|DaemonSet|Deployment)\b",
    re.I,
)


def _args_for_tool(
    tool: str, state: AgentState, *, ns: str, app: str, pod: str
) -> dict:
    if tool == "pods_list":
        return _pods_list_args(ns)
    if tool == "events_list":
        return {"namespace": ns} if ns else {}
    if tool == "pods_get":
        args: dict = {}
        if ns:
            args["namespace"] = ns
        if pod:
            args["name"] = pod
        return args
    if tool == "pods_log":
        args = {}
        if ns:
            args["namespace"] = ns
        if pod:
            args["name"] = pod
        return args
    if tool == "resources_list":
        # Prefer the workload kind from investigate context (STS vs Deployment).
        kind = "Deployment"
        question = state.get("current_question") or ""
        match = _WORKLOAD_KIND_RE.search(question)
        if match:
            kind = match.group(1)
            # Normalize casing to API kind names
            kind = {
                "deployment": "Deployment",
                "statefulset": "StatefulSet",
                "deploymentconfig": "DeploymentConfig",
                "daemonset": "DaemonSet",
            }.get(kind.lower(), kind)
        args = {"kind": kind}
        if ns:
            args["namespace"] = ns
        return args
    return {"namespace": ns} if ns else {}


def _pods_list_args(ns: str) -> dict:
    return {"namespace": ns} if ns else {}


def _qualified_name(short: str, state: AgentState) -> str | None:
    """Map short playbook tool name to a selected qualified tool."""
    selected = state.get("selected_tools") or []
    for tool in selected:
        q = tool.get("qualified_name") or ""
        name = q.split(SEPARATOR, 1)[-1]
        if name == short or (short == "pods_list" and name == "pods_list_in_namespace"):
            return q
        # Allow pods_list alias when only pods_list_in_namespace is registered
        if short == "pods_list" and name == "pods_list":
            return q

    # Fallback known provider prefix
    if short == "pods_list":
        return "ocp-mcp:pods_list"
    return f"ocp-mcp:{short}"


def _looks_like_investigation(question: str) -> bool:
    return bool(_INVESTIGATE_RE.search(question))


def _resolve_namespace(state: AgentState) -> str:
    q = state.get("current_question") or ""
    match = _NS_RE.search(q)
    if match:
        return match.group(1)
    for entity in state.get("active_subjects") or []:
        if entity.get("namespace"):
            return entity["namespace"]
    if len(app_config.WATCH_NAMESPACES) == 1:
        return app_config.WATCH_NAMESPACES[0]
    if app_config.WATCH_NAMESPACES:
        return app_config.WATCH_NAMESPACES[0]
    return ""


def _resolve_app(state: AgentState) -> str:
    q = state.get("current_question") or ""
    for pattern in (_APP_RE, _LABEL_APP_RE):
        match = pattern.search(q)
        if match:
            return match.group(1)
    return ""


def _resolve_pod(state: AgentState, app: str) -> str:
    prefix = f"{app}-" if app else ""
    for fact in reversed(facts_for_playbooks(state)):
        if fact.get("key") != "symptom" or fact.get("subject_type") != "pod":
            continue
        subject = fact["subject"]
        name = subject.split("/", 1)[-1]
        if not app or name.startswith(prefix) or name == app:
            return name
    for entity in state.get("active_subjects") or []:
        if entity.get("type") == "pod":
            name = entity["name"]
            if not app or name.startswith(prefix) or name == app:
                return name
    return ""
