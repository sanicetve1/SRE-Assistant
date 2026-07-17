"""AppFlowScanner — per-app Route → Service → Endpoints → Pods → Nodes chain."""

from __future__ import annotations

import logging
from typing import Protocol

from app import config as app_config
from app.connection.client import OCPClient, pod_failure_reason
from app.connection.errors import AccessDeniedError, ClusterUnavailableError, format_api_error_message
from app.connection.factory import build_client
from app.scanner.change_context import build_change_context
from app.scanner.hop_evidence import build_insight, enrich_hops, is_demo_resource
from app.scanner.route_probe import HttpxRouteProber, RouteProber
from app.schemas.apps import AppFlowHop, AppFlowReport, AppFlowsReport, AppFilter, HopStatus
from app.schemas.health import utc_now_iso

logger = logging.getLogger(__name__)

_STATUS_RANK = {"fail": 5, "warn": 4, "unavailable": 3, "no_access": 2, "n/a": 1, "pass": 0}


class AppFlowClient(Protocol):
    mode: str

    def list_routes(self, namespace: str) -> list[dict]: ...
    def list_services(self, namespace: str) -> list[dict]: ...
    def list_endpoints(self, namespace: str) -> list[dict]: ...
    def list_pods(self, namespace: str) -> list[dict]: ...
    def list_deployments(self, namespace: str) -> list[dict]: ...
    def list_statefulsets(self, namespace: str) -> list[dict]: ...
    def list_events(self, namespace: str) -> list[dict]: ...

    # AE3+ — optional enrichment reads; scanner calls these via getattr so a
    # client that does not implement them degrades gracefully.
    def list_pod_metrics(self, namespace: str) -> list[dict]: ...


class AppFlowScanner:
    def __init__(
        self,
        client: AppFlowClient | None = None,
        route_prober: RouteProber | None = None,
    ) -> None:
        self._client = client
        self._route_prober = route_prober
        self._probe_routes = False

    def run(
        self,
        *,
        namespace_filter: str | None = None,
        app_filter: AppFilter | str | None = None,
        probe_routes: bool | None = None,
    ) -> AppFlowsReport:
        self._probe_routes = (
            probe_routes
            if probe_routes is not None
            else app_config.DASHBOARD_PROBE_ROUTES
        )
        try:
            client = self._client or build_client()
        except ClusterUnavailableError as exc:
            return AppFlowsReport(
                generated_at=utc_now_iso(),
                connection_mode=app_config.CONNECTION_MODE,
                apps=[],
                summary={"unavailable": 1},
            )

        apps: list[AppFlowReport] = []
        for ns in _namespaces(namespace_filter):
            try:
                apps.extend(self._scan_namespace(client, ns))
            except (AccessDeniedError, ClusterUnavailableError) as exc:
                logger.warning("app flow scan failed for %s: %s", ns, exc)
                apps.append(
                    AppFlowReport(
                        app=f"{ns}:namespace",
                        namespace=ns,
                        overall_status=_status_from_error(exc),
                        hops=[
                            AppFlowHop(
                                id="namespace",
                                label="Namespace access",
                                status=_status_from_error(exc),
                                detail=format_api_error_message(exc),
                            )
                        ],
                    )
                )

        summary: dict[str, int] = {}
        apps = _apply_app_filter(apps, app_filter)
        for app in apps:
            summary[app.overall_status] = summary.get(app.overall_status, 0) + 1

        return AppFlowsReport(
            generated_at=utc_now_iso(),
            connection_mode=client.mode,
            apps=sorted(apps, key=lambda a: (_STATUS_RANK.get(a.overall_status, 0), a.namespace, a.app), reverse=True),
            summary=summary,
        )

    def _scan_namespace(self, client: AppFlowClient, namespace: str) -> list[AppFlowReport]:
        routes, routes_err = _try_list(client.list_routes, namespace)
        services_list, services_err = _try_list(client.list_services, namespace)
        endpoints_list, _ = _try_list(client.list_endpoints, namespace)
        pods, _ = _try_list(client.list_pods, namespace)
        deployments_list, _ = _try_list(client.list_deployments, namespace)
        statefulsets_list, _ = _try_list(client.list_statefulsets, namespace)
        events, _ = _try_list(client.list_events, namespace)

        if not routes and not services_list and (routes_err or services_err):
            raise AccessDeniedError(routes_err or services_err or "namespace access denied")

        services = {s["metadata"]["name"]: s for s in services_list}
        endpoints = {e["metadata"]["name"]: e for e in endpoints_list}
        deployments = {d["metadata"]["name"]: d for d in deployments_list}
        statefulsets = {s["metadata"]["name"]: s for s in statefulsets_list}

        enrich_ctx = _build_enrichment_context(client, namespace)

        seen: set[str] = set()
        reports: list[AppFlowReport] = []

        for route in routes:
            svc_name = route.get("spec", {}).get("to", {}).get("name", "")
            if not svc_name or svc_name in seen:
                continue
            seen.add(svc_name)
            reports.append(
                self._build_app(
                    namespace=namespace,
                    app_name=svc_name,
                    route=route,
                    service=services.get(svc_name),
                    endpoints=endpoints.get(svc_name),
                    pods=pods,
                    deployments=deployments,
                    statefulsets=statefulsets,
                    events=events,
                    client=client,
                    enrich_ctx=enrich_ctx,
                )
            )

        for svc_name, service in sorted(services.items()):
            if svc_name in seen:
                continue
            if not service.get("spec", {}).get("selector"):
                continue
            seen.add(svc_name)
            reports.append(
                self._build_app(
                    namespace=namespace,
                    app_name=svc_name,
                    route=None,
                    service=service,
                    endpoints=endpoints.get(svc_name),
                    pods=pods,
                    deployments=deployments,
                    statefulsets=statefulsets,
                    events=events,
                    client=client,
                    enrich_ctx=enrich_ctx,
                )
            )

        return reports

    def _build_app(
        self,
        *,
        namespace: str,
        app_name: str,
        route: dict | None,
        service: dict | None,
        endpoints: dict | None,
        pods: list[dict],
        deployments: dict[str, dict],
        statefulsets: dict[str, dict],
        events: list[dict],
        client: AppFlowClient | None = None,
        enrich_ctx: object | None = None,
    ) -> AppFlowReport:
        workload_kind, workload = _find_workload(app_name, deployments, statefulsets)
        matched_pods = _pods_for_service(service, pods) if service else []
        app_events = _events_for_app(events, app_name, matched_pods)

        hops: list[AppFlowHop] = []
        hops.append(_hop_route(route, app_name))
        traffic_hop = self._hop_traffic(route)
        if traffic_hop is not None:
            hops.append(traffic_hop)
        hops.append(_hop_service(service, app_name))
        hops.append(_hop_endpoints(endpoints, matched_pods, service))
        hops.append(_hop_pods(matched_pods))
        hops.append(_hop_nodes(matched_pods))

        hops = enrich_hops(
            hops,
            namespace=namespace,
            app_name=app_name,
            route=route,
            service=service,
            endpoints=endpoints,
            pods=matched_pods,
            events=app_events,
        )

        overall = _worst_status(h.status for h in hops)
        insight = build_insight(hops, matched_pods, app_events) if overall in {"fail", "warn"} else None
        change_ctx = build_change_context(
            workload_kind=workload_kind,
            workload=workload,
            pods=matched_pods,
            events=app_events,
            app_failing=overall in {"fail", "warn"},
        )
        http_degraded = _is_http_degraded(hops)
        prompt = _investigate_prompt(
            namespace,
            app_name,
            hops,
            matched_pods,
            insight=insight,
            change_context=change_ctx,
        )
        seed = _investigate_seed(
            namespace=namespace,
            app_name=app_name,
            hops=hops,
            matched_pods=matched_pods,
            change_context=change_ctx,
            overall_status=overall,
            workload_kind=workload_kind,
        )
        diagnosis = _scan_diagnosis(
            namespace=namespace,
            app_name=app_name,
            hops=hops,
            matched_pods=matched_pods,
            app_events=app_events,
            workload_kind=workload_kind,
            workload=workload,
            overall_status=overall,
        )
        enrichment = _scan_enrichment(
            client=client,
            namespace=namespace,
            app_name=app_name,
            matched_pods=matched_pods,
            workload_kind=workload_kind,
            workload=workload,
            app_events=app_events,
            route=route,
            ctx=enrich_ctx,
        )

        return AppFlowReport(
            app=app_name,
            namespace=namespace,
            workload_kind=workload_kind,
            route_host=(route.get("spec", {}).get("host") if route else None),
            has_route=route is not None,
            is_demo=is_demo_resource(route, service, workload),
            insight=insight,
            change_context=change_ctx,
            http_degraded=http_degraded,
            overall_status=overall,
            hops=hops,
            investigate_prompt=prompt,
            investigate_seed=seed,
            diagnosis=diagnosis,
            enrichment=enrichment,
        )

    def _hop_traffic(self, route: dict | None) -> AppFlowHop | None:
        if not self._probe_routes or route is None:
            return None
        host = route.get("spec", {}).get("host")
        if not host:
            return None
        prober = self._route_prober or HttpxRouteProber(
            samples=app_config.DASHBOARD_PROBE_SAMPLES,
            timeout_sec=app_config.DASHBOARD_PROBE_TIMEOUT_SEC,
            verify_ssl=not app_config.DASHBOARD_PROBE_INSECURE,
        )
        try:
            return prober.probe(host).hop()
        except Exception as exc:
            logger.warning("traffic probe failed for %s: %s", host, exc)
            return AppFlowHop(
                id="traffic",
                label="Route traffic",
                status="unavailable",
                detail="probe error",
            )


def _is_http_degraded(hops: list[AppFlowHop]) -> bool:
    traffic = next((h for h in hops if h.id == "traffic"), None)
    pods = next((h for h in hops if h.id == "pods"), None)
    if not traffic or traffic.status not in {"fail", "warn"}:
        return False
    return pods is not None and pods.status == "pass"


def _apply_app_filter(apps: list[AppFlowReport], app_filter: AppFilter | str | None) -> list[AppFlowReport]:
    if not app_filter or app_filter == "all":
        return apps
    if app_filter == "failing":
        return [a for a in apps if a.overall_status in {"fail", "warn"}]
    if app_filter == "routes":
        return [a for a in apps if a.has_route]
    if app_filter == "demo":
        return [a for a in apps if a.is_demo]
    return apps


def _events_for_app(events: list[dict], app_name: str, pods: list[dict]) -> list[dict]:
    related = {app_name} | {p["metadata"]["name"] for p in pods}
    return [
        event
        for event in events
        if event.get("involvedObject", {}).get("name") in related
    ]


def _hop_route(route: dict | None, svc_name: str) -> AppFlowHop:
    if route is None:
        return AppFlowHop(
            id="route",
            label="Route",
            status="n/a",
            detail="No route (internal-only service)",
        )
    host = route.get("spec", {}).get("host") or "(pending host)"
    if _route_admitted(route):
        return AppFlowHop(id="route", label="Route", status="pass", detail=host)
    return AppFlowHop(
        id="route",
        label="Route",
        status="warn",
        detail=f"{host} (not admitted)",
    )


def _hop_service(service: dict | None, name: str) -> AppFlowHop:
    if service is None:
        return AppFlowHop(
            id="service",
            label="Service",
            status="fail",
            detail=f"{name} not found",
        )
    ports = service.get("spec", {}).get("ports", [])
    port_txt = str(ports[0].get("port")) if ports else "?"
    return AppFlowHop(
        id="service",
        label="Service",
        status="pass",
        detail=f"{name}:{port_txt}",
    )


def _hop_endpoints(
    endpoints: dict | None,
    pods: list[dict],
    service: dict | None,
) -> AppFlowHop:
    ready, not_ready = _endpoint_counts(endpoints)
    desired = len(pods) if pods else (service and service.get("spec", {}).get("selector") and ready + not_ready) or 0
    if desired == 0 and ready == 0 and not_ready == 0:
        if service is None:
            return AppFlowHop(id="endpoints", label="Endpoints", status="fail", detail="0 ready (no service)")
        return AppFlowHop(id="endpoints", label="Endpoints", status="fail", detail="0 ready (no backends)")

    detail = f"{ready}/{max(ready + not_ready, desired, len(pods))} ready"
    if ready == 0:
        st: HopStatus = "fail"
    elif not_ready > 0 or (pods and ready < len(pods)):
        st = "warn"
    else:
        st = "pass"
    return AppFlowHop(id="endpoints", label="Endpoints", status=st, detail=detail)


def _hop_pods(pods: list[dict]) -> AppFlowHop:
    if not pods:
        return AppFlowHop(id="pods", label="Pods", status="fail", detail="No matching pods")

    counts: dict[str, int] = {}
    for pod in pods:
        label = _pod_status_label(pod)
        counts[label] = counts.get(label, 0) + 1
    detail = ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))

    if any(_pod_status_label(p) not in {"Running", "Completed", "Succeeded"} for p in pods):
        if any(_pod_status_label(p) in {"CrashLoop", "ImagePullBackOff", "CreateContainerConfigError", "Failed"} for p in pods):
            st: HopStatus = "fail"
        else:
            st = "warn"
    elif all(_pod_status_label(p) in {"Completed", "Succeeded"} for p in pods):
        st = "warn"
    else:
        st = "pass"
    return AppFlowHop(id="pods", label="Pods", status=st, detail=detail)


def _hop_nodes(pods: list[dict]) -> AppFlowHop:
    if not pods:
        return AppFlowHop(id="nodes", label="Nodes", status="n/a", detail="No pods scheduled")
    nodes = sorted({(p.get("spec") or {}).get("node_name") or (p.get("spec") or {}).get("nodeName") or "unscheduled" for p in pods})
    if "unscheduled" in nodes and len(nodes) == 1:
        return AppFlowHop(id="nodes", label="Nodes", status="warn", detail="unscheduled")
    return AppFlowHop(id="nodes", label="Node", status="pass", detail=", ".join(nodes))


def _pod_status_label(pod: dict) -> str:
    reason = pod_failure_reason(pod)
    if reason:
        return reason
    for cs in _container_statuses(pod):
        state = cs.get("state") or {}
        waiting = state.get("waiting") or {}
        if waiting.get("reason"):
            return waiting["reason"]
        terminated = state.get("terminated") or {}
        if terminated.get("reason"):
            return terminated["reason"]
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


def _pods_for_service(service: dict | None, pods: list[dict]) -> list[dict]:
    if not service:
        return []
    selector = service.get("spec", {}).get("selector") or {}
    if not selector:
        return []
    matched = []
    for pod in pods:
        labels = pod.get("metadata", {}).get("labels") or {}
        if all(labels.get(k) == v for k, v in selector.items()):
            matched.append(pod)
    return matched


def _endpoint_counts(endpoints: dict | None) -> tuple[int, int]:
    if not endpoints:
        return 0, 0
    ready = 0
    not_ready = 0
    for subset in endpoints.get("subsets") or []:
        ready += len(subset.get("addresses") or [])
        not_ready += len(subset.get("notReadyAddresses") or subset.get("not_ready_addresses") or [])
    return ready, not_ready


def _scan_diagnosis(
    *,
    namespace: str,
    app_name: str,
    hops: list[AppFlowHop],
    matched_pods: list[dict],
    app_events: list[dict],
    workload_kind: str | None,
    workload: dict | None,
    overall_status: str,
) -> dict | None:
    """DD1: run the deterministic engine at scan time (flag-gated).

    Returns ``Diagnosis.model_dump()`` when ``DASHBOARD_DIAGNOSIS`` is on,
    else ``None`` (byte-identical report to today). Never raises into the scan.
    """
    if not getattr(app_config, "DASHBOARD_DIAGNOSIS", False):
        return None
    try:
        from app.diagnostic import build_scan_snapshot, diagnose

        snap = build_scan_snapshot(
            namespace=namespace,
            app=app_name,
            hops=hops,
            pods=matched_pods,
            events=app_events,
            workload_kind=workload_kind,
            workload=workload,
        )
        return diagnose(snap).model_dump()
    except Exception:
        logger.exception("scan-time diagnosis failed for %s/%s", namespace, app_name)
        return None


def _build_enrichment_context(client: AppFlowClient, namespace: str) -> object | None:
    """AE: fetch per-namespace reads once for enrichment (flag-gated).

    Returns ``None`` when the flag is off. AE2 needs no extra reads (pod basics
    + rollout come from data already fetched), so this returns a bare context;
    later phases populate it with metrics / configmaps / secrets / pvcs / etc.
    """
    if not getattr(app_config, "APP_CARD_ENRICHMENT", False):
        return None
    try:
        from app.scanner.enrichment.context import build_context

        return build_context(client, namespace)
    except Exception:
        logger.exception("enrichment context build failed for %s", namespace)
        return None


def _scan_enrichment(
    *,
    client: AppFlowClient | None,
    namespace: str,
    app_name: str,
    matched_pods: list[dict],
    workload_kind: str | None,
    workload: dict | None,
    app_events: list[dict],
    route: dict | None,
    ctx: object | None,
) -> "AppEnrichment | None":
    """AE: build the app card enrichment payload (flag-gated, best-effort).

    Returns ``None`` when ``APP_CARD_ENRICHMENT`` is off (report unchanged).
    Never raises into the scan.
    """
    if not getattr(app_config, "APP_CARD_ENRICHMENT", False):
        return None
    try:
        from app.scanner.enrichment.builder import build_enrichment

        return build_enrichment(
            app_name=app_name,
            matched_pods=matched_pods,
            workload_kind=workload_kind,
            workload=workload,
            app_events=app_events,
            route=route,
            ctx=ctx,
        )
    except Exception:
        logger.exception("scan-time enrichment failed for %s", namespace)
        return None


def _investigate_seed(
    *,
    namespace: str,
    app_name: str,
    hops: list[AppFlowHop],
    matched_pods: list[dict],
    change_context,
    overall_status: str,
    workload_kind: str | None,
) -> dict | None:
    """Structured diagnostic seed for chat investigate (D06)."""
    from app import config as app_config

    if not getattr(app_config, "DIAGNOSTIC_USE_DASHBOARD_SEED", True):
        return None
    try:
        from app.diagnostic.snapshot import snapshot_from_app_flow

        payload = {
            "app": app_name,
            "namespace": namespace,
            "workload_kind": workload_kind,
            "overall_status": overall_status,
            "hops": [h.model_dump() for h in hops],
            "change_context": (
                change_context.model_dump()
                if change_context is not None and hasattr(change_context, "model_dump")
                else change_context
            ),
            "pod_names": [
                p.get("metadata", {}).get("name")
                for p in matched_pods
                if p.get("metadata", {}).get("name")
            ],
        }
        snap = snapshot_from_app_flow(payload)
        return snap.model_dump() if snap else None
    except Exception:
        return None


def _route_admitted(route: dict) -> bool:
    for ing in route.get("status", {}).get("ingress") or []:
        for cond in ing.get("conditions") or []:
            if cond.get("type") == "Admitted" and cond.get("status") == "True":
                return True
    return bool(route.get("status", {}).get("ingress"))


def _find_workload(
    app_name: str,
    deployments: dict[str, dict],
    statefulsets: dict[str, dict],
) -> tuple[str | None, dict | None]:
    if app_name in deployments:
        return "Deployment", deployments[app_name]
    if app_name in statefulsets:
        return "StatefulSet", statefulsets[app_name]
    return None, None


def _investigate_prompt(
    namespace: str,
    app_name: str,
    hops: list[AppFlowHop],
    pods: list[dict],
    *,
    insight: str | None = None,
    change_context=None,
) -> str | None:
    failing_hops = [h for h in hops if h.status in {"fail", "warn"}]
    if not failing_hops:
        return None

    hop_lines = "; ".join(f"{h.label}={h.status} ({h.detail})" for h in failing_hops[:6])
    bad_pods = [
        p["metadata"]["name"]
        for p in pods
        if _pod_status_label(p) not in {"Running", "Completed", "Succeeded"}
    ]
    lines = [
        f"Investigate ONLY app '{app_name}' in namespace '{namespace}'.",
        f"Scope: resources labeled app={app_name} (pods, Service, Route, Endpoints).",
        "Do NOT use other apps in the same namespace as evidence "
        "(ignore neighbors like flow-healthy unless the user asks).",
        f"Dashboard failing hops: {hop_lines}.",
    ]
    if insight:
        lines.append(f"Dashboard insight: {insight}")
    if change_context is not None:
        summary = getattr(change_context, "summary_line", None)
        text = summary() if callable(summary) else None
        if text:
            lines.append(f"Workload context: {text}")
    if bad_pods:
        lines.append(
            "Focus pods: "
            + ", ".join(bad_pods[:4])
            + ". Use pods_list/pods_get/events_list scoped to these names or label "
            f"app={app_name}, then summarize CreateContainerConfigError / endpoints / route."
        )
    else:
        lines.append(
            f"List pods and events for label app={app_name} only; "
            "check route, service selectors, and endpoints for this app, then answer."
        )
    lines.append(
        "In Finding/Evidence, cite only this app's resources. "
        "Suggested oc commands must target this app's pods/services/routes."
    )
    return " ".join(lines)


def _worst_status(statuses) -> HopStatus:
    best = "pass"
    for st in statuses:
        if _STATUS_RANK.get(st, 0) > _STATUS_RANK.get(best, 0):
            best = st
    return best  # type: ignore[return-value]


def _status_from_error(exc: Exception) -> HopStatus:
    if isinstance(exc, AccessDeniedError):
        return "no_access"
    return "unavailable"


def _try_list(fn, namespace: str) -> tuple[list[dict], str | None]:
    try:
        return fn(namespace), None
    except AccessDeniedError as exc:
        logger.warning("list failed for %s: %s", namespace, exc)
        return [], format_api_error_message(exc)
    except ClusterUnavailableError:
        raise
    except Exception as exc:
        logger.warning("list failed: %s", exc)
        return [], None


def _namespaces(namespace_filter: str | None) -> list[str]:
    if namespace_filter:
        return [namespace_filter]
    return list(app_config.WATCH_NAMESPACES)
