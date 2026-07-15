"""Read-only oc command builders for dashboard hops (Phase 13)."""

from __future__ import annotations

from app.schemas.apps import FlowCommand

_READ_ONLY = "read-only"


def describe_pod_command(namespace: str, pod_name: str) -> FlowCommand:
    return FlowCommand(
        action="Describe pod",
        command=f"oc describe pod -n {namespace} {pod_name}",
        reason="Inspect pod conditions, events, and container state",
        risk=_READ_ONLY,
    )


def logs_pod_command(namespace: str, pod_name: str, *, tail: int = 50) -> FlowCommand:
    return FlowCommand(
        action="Tail pod logs",
        command=f"oc logs -n {namespace} {pod_name} --tail={tail}",
        reason="Recent container log output",
        risk=_READ_ONLY,
    )


def events_for_pod_command(namespace: str, pod_name: str) -> FlowCommand:
    return FlowCommand(
        action="Pod events",
        command=(
            f"oc get events -n {namespace} "
            f"--field-selector involvedObject.name={pod_name} "
            f"--sort-by='.lastTimestamp'"
        ),
        reason="Events for this pod",
        risk=_READ_ONLY,
    )


def namespace_events_command(namespace: str) -> FlowCommand:
    return FlowCommand(
        action="Namespace events",
        command=f"oc get events -n {namespace} --sort-by='.lastTimestamp'",
        reason="Recent namespace events",
        risk=_READ_ONLY,
    )


def get_endpoints_command(namespace: str, service_name: str) -> FlowCommand:
    return FlowCommand(
        action="Get endpoints",
        command=f"oc get endpoints -n {namespace} {service_name} -o wide",
        reason="Service backend addresses and readiness",
        risk=_READ_ONLY,
    )


def describe_route_command(namespace: str, route_name: str) -> FlowCommand:
    return FlowCommand(
        action="Describe route",
        command=f"oc describe route -n {namespace} {route_name}",
        reason="Route admission, host, and target service",
        risk=_READ_ONLY,
    )


def get_pods_command(namespace: str, label_selector: str) -> FlowCommand:
    return FlowCommand(
        action="List matching pods",
        command=f"oc get pods -n {namespace} -l {label_selector}",
        reason="Pods selected by the Service",
        risk=_READ_ONLY,
    )
