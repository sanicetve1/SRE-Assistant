"""Phase 13 — evidence and commands for app flow hops."""

from __future__ import annotations

import re

from app.connection.client import pod_failure_reason
from app.scanner import oc_commands
from app.schemas.apps import AppFlowHop, FlowCommand, FlowEvidenceItem


def enrich_hops(
    hops: list[AppFlowHop],
    *,
    namespace: str,
    app_name: str,
    route: dict | None,
    service: dict | None,
    endpoints: dict | None,
    pods: list[dict],
    events: list[dict],
) -> list[AppFlowHop]:
    """Attach checklist evidence for every hop that has an enricher.

    Pass hops get evidence (Host/TLS/Selector/…) so the UI can show what was
    checked. Remediation commands stay on fail/warn only to avoid noise.
    """
    enriched: list[AppFlowHop] = []
    for hop in hops:
        builder = _ENRICHERS.get(hop.id)
        if builder is None or hop.status in {"n/a", "unavailable", "no_access"}:
            enriched.append(hop)
            continue
        evidence, commands = builder(
            hop=hop,
            namespace=namespace,
            app_name=app_name,
            route=route,
            service=service,
            endpoints=endpoints,
            pods=pods,
            events=events,
        )
        if hop.status not in {"fail", "warn"}:
            commands = []
        enriched.append(
            hop.model_copy(
                update={
                    "evidence": evidence,
                    "commands": commands,
                }
            )
        )
    return enriched


def build_insight(
    hops: list[AppFlowHop],
    pods: list[dict],
    events: list[dict],
) -> str | None:
    pod_reasons = {_pod_status_label(p) for p in pods}
    if "CreateContainerConfigError" in pod_reasons:
        for event in _warning_events(events):
            msg = (event.get("message") or "").lower()
            if "couldn't find key" in msg or "not found" in msg and "key" in msg:
                key_match = re.search(r"key ['\"]([^'\"]+)['\"]", event.get("message", ""), re.I)
                if key_match:
                    return f"Likely cause: missing ConfigMap/Secret key '{key_match.group(1)}'"
                return "Likely cause: missing ConfigMap or Secret key"
        return "Likely cause: container configuration error (check ConfigMap/Secret references)"

    if pod_reasons & {"ImagePullBackOff", "ErrImagePull"}:
        return "Likely cause: image pull failure (verify image name and registry access)"

    if pod_reasons & {"CrashLoopBackOff"}:
        return "Likely cause: container crashing on start (check logs and probe commands)"

    endpoints_hop = next((h for h in hops if h.id == "endpoints"), None)
    if endpoints_hop and endpoints_hop.status == "fail" and "0" in endpoints_hop.detail:
        if not pods:
            return "Service has no matching pods — check Deployment/StatefulSet and labels"
        return "Service has no ready endpoints — workloads not passing readiness"

    warning = _warning_events(events)
    if warning:
        msg = (warning[0].get("message") or "").strip()
        if msg:
            return f"Recent event: {_truncate(msg, 140)}"

    failing = [h for h in hops if h.status in {"fail", "warn"}]
    if failing:
        return f"Issue at: {failing[0].label} — {failing[0].detail}"

    return None


def is_demo_resource(*resources: dict | None) -> bool:
    for resource in resources:
        if not resource:
            continue
        labels = resource.get("metadata", {}).get("labels") or {}
        if labels.get("demo.ocp-agent.io/scenario") or labels.get("demo.ocp-agent.io/suite"):
            return True
    return False


def _enrich_route(**ctx) -> tuple[list[FlowEvidenceItem], list[FlowCommand]]:
    hop: AppFlowHop = ctx["hop"]
    route: dict | None = ctx["route"]
    namespace: str = ctx["namespace"]
    if not route:
        return [], []
    spec = route.get("spec", {})
    admitted = "yes" if hop.status == "pass" else ("no" if hop.status in {"fail", "warn"} else hop.status)
    evidence = [
        FlowEvidenceItem(label="Host", value=spec.get("host") or "(pending)"),
        FlowEvidenceItem(label="Admitted", value=admitted),
        FlowEvidenceItem(
            label="TLS",
            value=spec.get("tls", {}).get("termination") or "none",
        ),
        FlowEvidenceItem(label="Target", value=spec.get("to", {}).get("name") or "?"),
    ]
    if hop.status == "warn":
        evidence.append(FlowEvidenceItem(label="Note", value=hop.detail))
    commands = [
        oc_commands.describe_route_command(namespace, route["metadata"]["name"]),
    ]
    return evidence, commands


def _enrich_service(**ctx) -> tuple[list[FlowEvidenceItem], list[FlowCommand]]:
    service: dict | None = ctx["service"]
    namespace: str = ctx["namespace"]
    app_name: str = ctx["app_name"]
    if not service:
        return [FlowEvidenceItem(label="Error", value=f"Service {app_name} not found")], []

    spec = service.get("spec", {})
    selector = spec.get("selector") or {}
    selector_txt = ",".join(f"{k}={v}" for k, v in sorted(selector.items()))
    ports = spec.get("ports", [])
    port_txt = ", ".join(f"{p.get('port')}/{p.get('protocol', 'TCP')}" for p in ports) or "?"
    evidence = [
        FlowEvidenceItem(label="Type", value=spec.get("type") or "ClusterIP"),
        FlowEvidenceItem(label="Ports", value=port_txt),
        FlowEvidenceItem(label="Selector", value=selector_txt or "(none)"),
    ]
    commands = [
        oc_commands.get_endpoints_command(namespace, app_name),
    ]
    if selector_txt:
        commands.append(oc_commands.get_pods_command(namespace, selector_txt))
    return evidence, commands


def _enrich_endpoints(**ctx) -> tuple[list[FlowEvidenceItem], list[FlowCommand]]:
    endpoints: dict | None = ctx["endpoints"]
    pods: list[dict] = ctx["pods"]
    namespace: str = ctx["namespace"]
    app_name: str = ctx["app_name"]
    evidence: list[FlowEvidenceItem] = []
    ready_names: list[str] = []
    not_ready_names: list[str] = []

    if endpoints:
        for subset in endpoints.get("subsets") or []:
            for addr in subset.get("addresses") or []:
                ref = addr.get("targetRef", {})
                name = ref.get("name") or addr.get("ip", "?")
                ready_names.append(name)
            for addr in subset.get("notReadyAddresses") or subset.get("not_ready_addresses") or []:
                ref = addr.get("targetRef", {})
                name = ref.get("name") or addr.get("ip", "?")
                not_ready_names.append(name)

    if ready_names:
        evidence.append(
            FlowEvidenceItem(label="Ready", value=", ".join(ready_names[:8]))
        )
    if not_ready_names:
        evidence.append(
            FlowEvidenceItem(label="Not ready", value=", ".join(not_ready_names[:8]))
        )
    if not ready_names and not not_ready_names:
        evidence.append(FlowEvidenceItem(label="Backends", value="None registered"))

    commands = [oc_commands.get_endpoints_command(namespace, app_name)]
    if pods:
        bad = _first_bad_pod(pods)
        if bad:
            commands.append(
                oc_commands.events_for_pod_command(namespace, bad["metadata"]["name"])
            )
    commands.append(oc_commands.namespace_events_command(namespace))
    return evidence, commands


def _enrich_pods(**ctx) -> tuple[list[FlowEvidenceItem], list[FlowCommand]]:
    pods: list[dict] = ctx["pods"]
    events: list[dict] = ctx["events"]
    namespace: str = ctx["namespace"]
    evidence: list[FlowEvidenceItem] = []
    commands: list[FlowCommand] = []
    seen_cmds: set[str] = set()

    for pod in pods[:6]:
        name = pod["metadata"]["name"]
        status_label = _pod_status_label(pod)
        restarts = _pod_restart_count(pod)
        node = (pod.get("spec") or {}).get("node_name") or (pod.get("spec") or {}).get("nodeName") or "unscheduled"
        message = _pod_container_message(pod)
        age = _pod_age(pod)
        parts = [status_label]
        if restarts:
            parts.append(f"restarts={restarts}")
        if node != "unscheduled":
            parts.append(node)
        if age:
            parts.append(age)
        value = " · ".join(parts)
        if message:
            value = f"{value} — {_truncate(message, 100)}"
        evidence.append(FlowEvidenceItem(label=name, value=value))

        for cmd in _pod_commands(namespace, name, status_label):
            if cmd.command not in seen_cmds:
                seen_cmds.add(cmd.command)
                commands.append(cmd)

    for event in _events_for_pods(events, pods)[:3]:
        obj = event.get("involvedObject") or event.get("involved_object") or {}
        evidence.append(
            FlowEvidenceItem(
                label=f"Event {event.get('reason', 'Warning')}",
                value=_truncate(
                    f"{obj.get('name', '?')}: {event.get('message', '')}",
                    160,
                ),
            )
        )

    if not pods:
        commands.append(oc_commands.namespace_events_command(namespace))

    return evidence, commands[:6]


def _enrich_nodes(**ctx) -> tuple[list[FlowEvidenceItem], list[FlowCommand]]:
    pods: list[dict] = ctx["pods"]
    evidence: list[FlowEvidenceItem] = []
    for pod in pods:
        node = (pod.get("spec") or {}).get("node_name") or (pod.get("spec") or {}).get("nodeName")
        if node:
            evidence.append(
                FlowEvidenceItem(
                    label=pod["metadata"]["name"],
                    value=node,
                )
            )
    return evidence, []


def _enrich_traffic(**ctx) -> tuple[list[FlowEvidenceItem], list[FlowCommand]]:
    route: dict | None = ctx["route"]
    hop: AppFlowHop = ctx["hop"]
    if not route:
        return [], []
    host = route.get("spec", {}).get("host")
    evidence = [FlowEvidenceItem(label="Result", value=hop.detail)]
    commands = []
    if host:
        commands.append(
            FlowCommand(
                action="Probe route",
                command=f"curl -sk -o /dev/null -w '%{{http_code}}' https://{host}/",
                reason="Check HTTP status from the route",
                risk="read-only",
            )
        )
    return evidence, commands


_ENRICHERS = {
    "route": _enrich_route,
    "traffic": _enrich_traffic,
    "service": _enrich_service,
    "endpoints": _enrich_endpoints,
    "pods": _enrich_pods,
    "nodes": _enrich_nodes,
}


def _pod_commands(namespace: str, pod_name: str, status_label: str) -> list[FlowCommand]:
    cmds = [
        oc_commands.describe_pod_command(namespace, pod_name),
        oc_commands.events_for_pod_command(namespace, pod_name),
    ]
    if status_label in {"Running", "CrashLoopBackOff", "Error", "NotReady"}:
        cmds.append(oc_commands.logs_pod_command(namespace, pod_name))
    return cmds


def _pod_status_label(pod: dict) -> str:
    reason = pod_failure_reason(pod)
    if reason:
        return reason
    for cs in _container_statuses(pod):
        state = cs.get("state") or {}
        waiting = state.get("waiting") or {}
        if waiting.get("reason"):
            return waiting["reason"]
    phase = pod.get("status", {}).get("phase", "Unknown")
    if phase == "Running" and not _pod_ready(pod):
        return "NotReady"
    return phase


def _pod_ready(pod: dict) -> bool:
    for cond in pod.get("status", {}).get("conditions", []):
        if cond.get("type") == "Ready":
            return cond.get("status") == "True"
    return False


def _container_statuses(pod: dict) -> list[dict]:
    status = pod.get("status", {})
    return status.get("containerStatuses") or status.get("container_statuses") or []


def _pod_restart_count(pod: dict) -> int:
    return sum(cs.get("restartCount") or cs.get("restart_count") or 0 for cs in _container_statuses(pod))


def _pod_container_message(pod: dict) -> str | None:
    for cs in _container_statuses(pod):
        state = cs.get("state") or {}
        for phase in ("waiting", "terminated"):
            block = state.get(phase) or {}
            if block.get("message"):
                return block["message"]
    return None


def _pod_age(pod: dict) -> str | None:
    ts = pod.get("metadata", {}).get("creationTimestamp")
    return f"age={ts}" if ts else None


def _first_bad_pod(pods: list[dict]) -> dict | None:
    for pod in pods:
        if _pod_status_label(pod) not in {"Running", "Completed", "Succeeded"}:
            return pod
    return pods[0] if pods else None


def _warning_events(events: list[dict]) -> list[dict]:
    return [event for event in events if event.get("type") == "Warning"]


def _events_for_pods(events: list[dict], pods: list[dict]) -> list[dict]:
    names = {p["metadata"]["name"] for p in pods}
    matched = []
    for event in events:
        obj = event.get("involvedObject") or event.get("involved_object") or {}
        if obj.get("name") in names:
            matched.append(event)
    return matched


def _truncate(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"
