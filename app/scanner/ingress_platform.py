"""IG1 — shared ingress / router platform collector (fault correlation signals).

Collects ClusterOperator ``ingress``, IngressControllers, and router pods once
per scan. Pure aggregation helpers stay free of FastAPI; cluster I/O goes
through the injected client.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

from app.connection.errors import AccessDeniedError, ClusterUnavailableError
from app.schemas.apps import IngressPlatformSummary

logger = logging.getLogger(__name__)

INGRESS_OPERATOR_NAME = "ingress"
ROUTER_NAMESPACE = "openshift-ingress"
DEFAULT_ACTIONS_DEGRADED = [
    "Inspect ingress ClusterOperator: oc get clusteroperator ingress",
    "Inspect IngressControllers: oc get ingresscontroller -n openshift-ingress-operator",
    "Inspect router pods: oc get pods -n openshift-ingress",
    "Validate router TLS / default certificate secrets if rollout is stuck",
]


class IngressCollectorClient(Protocol):
    def list_cluster_operators(self) -> list[dict]: ...

    def list_ingress_controllers(self) -> list[dict]: ...

    def list_pods(self, namespace: str) -> list[dict]: ...


def collect_ingress_platform(
    client: IngressCollectorClient,
    *,
    admitted_routes: int = 0,
    rejected_routes: int = 0,
) -> IngressPlatformSummary:
    """Read shared ingress signals; never raises into the scan."""
    try:
        return _collect(client, admitted_routes=admitted_routes, rejected_routes=rejected_routes)
    except AccessDeniedError as exc:
        logger.info("ingress correlation: access denied (%s)", exc)
        return IngressPlatformSummary(
            status="unavailable",
            access_state="rbac_denied",
            detail=str(exc) or "Access denied (RBAC)",
        )
    except ClusterUnavailableError as exc:
        logger.warning("ingress correlation: cluster unavailable (%s)", exc)
        return IngressPlatformSummary(
            status="unavailable",
            access_state="unavailable",
            detail=str(exc) or "Cluster unavailable",
        )
    except Exception as exc:
        logger.warning("ingress correlation: collect failed", exc_info=True)
        return IngressPlatformSummary(
            status="unknown",
            access_state="unavailable",
            detail=str(exc) or "ingress collect failed",
        )


def apply_blast_radius(
    summary: IngressPlatformSummary,
    *,
    apps: list[dict[str, Any]],
) -> IngressPlatformSummary:
    """Annotate impact counts from the current flows report apps."""
    correlated = [
        a
        for a in apps
        if isinstance(a, dict) and _app_looks_ingress_correlated(a)
    ]
    namespaces = {str(a.get("namespace") or "") for a in correlated if a.get("namespace")}
    routes = sum(1 for a in correlated if a.get("has_route"))
    out = summary.model_copy(deep=True)
    out.affected_apps = len(correlated)
    out.affected_namespaces = len(namespaces)
    out.affected_routes = routes
    if out.status == "degraded" and correlated:
        if not out.likely_cause:
            out.likely_cause = _default_likely_cause(out)
        if not out.recommended_actions:
            out.recommended_actions = list(DEFAULT_ACTIONS_DEGRADED)
    return out


def evaluate_ingress_banner(
    summary: IngressPlatformSummary | None,
    *,
    apps: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Return a banner payload when shared ingress is degraded with impact."""
    if summary is None or summary.status != "degraded":
        return None
    if summary.affected_apps < 1 and not summary.operator_degraded and not summary.evidence:
        return None
    evidence = "; ".join(summary.evidence[:4]) if summary.evidence else (summary.detail or "")
    impact = (
        f"{summary.affected_apps} app(s) across {summary.affected_namespaces} namespace(s)"
        if summary.affected_apps
        else "platform ingress degraded (watching for app impact)"
    )
    detail_parts = [impact]
    if evidence:
        detail_parts.append(evidence)
    if summary.likely_cause:
        detail_parts.append(f"Likely: {summary.likely_cause}")
    names: list[str] = []
    for a in apps or []:
        if isinstance(a, dict) and _app_looks_ingress_correlated(a):
            names.append(str(a.get("app") or ""))
    return {
        "namespace": "_cluster",
        "severity": "high" if summary.operator_degraded or summary.affected_apps >= 2 else "medium",
        "title": "Shared ingress degradation",
        "detail": " · ".join(detail_parts),
        "affected_apps": summary.affected_apps,
        "affected_app_names": names[:8],
    }


def stamp_platform_ingress(
    platform: Any,
    summary: IngressPlatformSummary | None,
) -> Any:
    """Copy ingress fields onto a PlatformSnapshot (or None → leave None)."""
    if platform is None or summary is None:
        return platform
    if summary.access_state in {"rbac_denied", "unavailable"} and summary.status != "degraded":
        return platform
    platform.ingress_degraded = summary.status == "degraded"
    platform.ingress_detail = summary.detail or summary.operator_detail
    platform.ingress_controllers_desired = summary.controllers
    platform.ingress_controllers_available = summary.controllers_available
    platform.ingress_router_pods = summary.router_pods
    platform.ingress_router_pods_ready = summary.router_pods_ready
    return platform


def _collect(
    client: IngressCollectorClient,
    *,
    admitted_routes: int,
    rejected_routes: int,
) -> IngressPlatformSummary:
    evidence: list[str] = []
    operator_degraded = False
    operator_progressing = False
    operator_detail: str | None = None

    operators = client.list_cluster_operators()
    ingress_op = next(
        (o for o in operators if (o.get("metadata") or {}).get("name") == INGRESS_OPERATOR_NAME),
        None,
    )
    if ingress_op is None:
        evidence.append("ingress ClusterOperator not found")
    else:
        degraded, progressing, detail = _operator_conditions(ingress_op)
        operator_degraded = degraded
        operator_progressing = progressing
        operator_detail = detail
        if degraded:
            evidence.append(f"Ingress operator: Degraded ({detail or 'see conditions'})")
        elif progressing:
            evidence.append(f"Ingress operator: Progressing ({detail or 'rollout'})")
        else:
            evidence.append("Ingress operator: Available")

    controllers = client.list_ingress_controllers()
    desired = len(controllers)
    available = 0
    for ic in controllers:
        name = (ic.get("metadata") or {}).get("name") or "ingresscontroller"
        avail_replicas, desired_replicas = _ic_replicas(ic)
        if desired_replicas <= 0:
            # Spec may omit; treat Available condition.
            if _ic_available(ic):
                available += 1
            else:
                evidence.append(f"IngressController {name}: not Available")
        elif avail_replicas >= desired_replicas and desired_replicas > 0:
            available += 1
        else:
            evidence.append(
                f"IngressController {name}: {avail_replicas}/{desired_replicas} available"
            )

    pods = client.list_pods(ROUTER_NAMESPACE)
    router_pods = len(pods)
    router_ready = sum(1 for p in pods if _pod_ready(p))
    if router_pods > 0 and router_ready < router_pods:
        evidence.append(f"{router_pods - router_ready} router pod(s) not Ready")
    elif router_pods == 0 and desired > 0:
        evidence.append("No router pods found in openshift-ingress")

    degraded = bool(
        operator_degraded
        or (desired > 0 and available < desired)
        or (router_pods > 0 and router_ready < router_pods)
        or (desired > 0 and router_pods == 0)
    )
    status = "degraded" if degraded else "healthy"
    detail = None
    if degraded:
        detail = "; ".join(evidence[:3]) if evidence else "ingress platform degraded"
    elif desired or router_pods:
        detail = (
            f"{desired} controllers · {router_ready}/{router_pods or router_ready} router pods"
            f" · {admitted_routes} admitted routes"
        )

    actions = list(DEFAULT_ACTIONS_DEGRADED) if degraded else []
    return IngressPlatformSummary(
        status=status,
        controllers=desired,
        controllers_available=available,
        router_pods=router_pods,
        router_pods_ready=router_ready,
        admitted_routes=admitted_routes,
        rejected_routes=rejected_routes,
        operator_degraded=operator_degraded,
        operator_progressing=operator_progressing,
        operator_detail=operator_detail,
        evidence=evidence,
        likely_cause=_default_likely_cause_from_flags(
            operator_degraded=operator_degraded,
            controllers_short=desired > 0 and available < desired,
            routers_short=router_pods > 0 and router_ready < router_pods,
        )
        if degraded
        else None,
        recommended_actions=actions,
        access_state="ok",
        detail=detail,
    )


def _default_likely_cause(summary: IngressPlatformSummary) -> str:
    return _default_likely_cause_from_flags(
        operator_degraded=summary.operator_degraded,
        controllers_short=summary.controllers > 0
        and summary.controllers_available < summary.controllers,
        routers_short=summary.router_pods > 0
        and summary.router_pods_ready < summary.router_pods,
    )


def _default_likely_cause_from_flags(
    *,
    operator_degraded: bool,
    controllers_short: bool,
    routers_short: bool,
) -> str:
    if routers_short and controllers_short:
        return "Router rollout or IngressController availability is impaired"
    if routers_short:
        return "One or more router pods are not Ready"
    if controllers_short:
        return "IngressController desired replicas are not available"
    if operator_degraded:
        return "ingress ClusterOperator is Degraded"
    return "Shared ingress path is degraded"


def _operator_conditions(op: dict) -> tuple[bool, bool, str | None]:
    conditions = (op.get("status") or {}).get("conditions") or []
    degraded = False
    progressing = False
    messages: list[str] = []
    for c in conditions:
        if not isinstance(c, dict):
            continue
        ctype = c.get("type")
        status = str(c.get("status") or "")
        if ctype == "Degraded" and status == "True":
            degraded = True
            if c.get("message"):
                messages.append(str(c["message"]))
        if ctype == "Progressing" and status == "True":
            progressing = True
            if c.get("message"):
                messages.append(str(c["message"]))
        if ctype == "Available" and status == "False":
            degraded = True
            if c.get("message"):
                messages.append(str(c["message"]))
    return degraded, progressing, "; ".join(messages[:2]) if messages else None


def _ic_replicas(ic: dict) -> tuple[int, int]:
    status = ic.get("status") or {}
    spec = ic.get("spec") or {}
    if status.get("replicas") is not None:
        desired = int(status.get("replicas") or 0)
    elif spec.get("replicas") is not None:
        desired = int(spec.get("replicas") or 0)
    else:
        desired = 0
    available = int(status.get("availableReplicas") or 0)
    return available, desired


def _ic_available(ic: dict) -> bool:
    for c in (ic.get("status") or {}).get("conditions") or []:
        if isinstance(c, dict) and c.get("type") == "Available":
            return str(c.get("status")) == "True"
    # No condition → assume ok if availableReplicas > 0
    return int((ic.get("status") or {}).get("availableReplicas") or 0) > 0


def _pod_ready(pod: dict) -> bool:
    status = pod.get("status") or {}
    if str(status.get("phase") or "") != "Running":
        return False
    for c in status.get("conditions") or []:
        if isinstance(c, dict) and c.get("type") == "Ready":
            return str(c.get("status")) == "True"
    container_statuses = status.get("containerStatuses") or status.get("container_statuses") or []
    if container_statuses:
        return all(bool(cs.get("ready")) for cs in container_statuses if isinstance(cs, dict))
    return False


def _app_looks_ingress_correlated(app: dict[str, Any]) -> bool:
    if app.get("overall_status") not in {"fail", "warn", "degraded"}:
        return False
    hops = app.get("hops") or []
    for hop in hops:
        if not isinstance(hop, dict):
            continue
        if hop.get("id") in {"traffic", "route"} and hop.get("status") in {
            "fail",
            "warn",
            "degraded",
        }:
            return True
    diag = app.get("diagnosis") or {}
    if diag.get("root_cause") in {
        "traffic_http_error",
        "route_not_admitted",
        "ingress_platform_degraded",
    }:
        return True
    return False
