"""HealthScanner — aggregated pass/warn/fail checks for the dashboard."""

from __future__ import annotations

import logging
from typing import Protocol

from app import config as app_config
from app.connection.client import (
    OCPClient,
    cluster_upgrade_in_progress,
    deployment_replica_mismatch,
    node_not_ready,
    operator_degraded,
    pod_failure_reason,
)
from app.connection.errors import AccessDeniedError, ClusterUnavailableError
from app.connection.factory import build_client
from app.schemas.health import (
    CheckStatus,
    HealthCheck,
    HealthReport,
    summarize_checks,
    utc_now_iso,
)

logger = logging.getLogger(__name__)

_WARNING_EVENT_REASONS = frozenset(
    {"Failed", "BackOff", "Unhealthy", "FailedScheduling", "FailedMount"}
)


class ClusterClient(Protocol):
    mode: str

    def get_cluster_version(self) -> dict: ...
    def list_cluster_operators(self) -> list[dict]: ...
    def list_nodes(self) -> list[dict]: ...
    def list_pods(self, namespace: str) -> list[dict]: ...
    def list_deployments(self, namespace: str) -> list[dict]: ...
    def list_events(self, namespace: str) -> list[dict]: ...
    def server_version(self) -> str | None: ...


class HealthScanner:
    """Run platform and namespace health checks with graceful RBAC degradation."""

    def __init__(self, client: ClusterClient | None = None) -> None:
        self._client = client

    def run(self, *, namespace_filter: str | None = None, scope: str | None = None) -> HealthReport:
        try:
            client = self._client or build_client()
        except ClusterUnavailableError as exc:
            return self._unavailable_report(str(exc))

        checks: list[HealthCheck] = []
        cluster_version: str | None = None

        try:
            cluster_version = client.server_version()
        except (AccessDeniedError, ClusterUnavailableError) as exc:
            checks.append(_platform_check(
                "cluster_api",
                _status_from_error(exc),
                "Cluster API version",
                str(exc),
            ))

        checks.extend(self._platform_checks(client))
        namespaces = _namespaces_to_scan(namespace_filter)
        for ns in namespaces:
            checks.extend(self._namespace_checks(client, ns))

        if scope == "cluster":
            checks = [c for c in checks if c.category == "platform"]
        elif scope == "namespace":
            checks = [c for c in checks if c.category == "namespace"]

        return HealthReport(
            generated_at=utc_now_iso(),
            connection_mode=client.mode,
            cluster_version=cluster_version,
            checks=checks,
            summary=summarize_checks(checks),
        )

    def _platform_checks(self, client: ClusterClient) -> list[HealthCheck]:
        checks: list[HealthCheck] = []

        checks.append(self._check_cluster_operators(client))
        checks.append(self._check_nodes(client))
        checks.append(self._check_cluster_version(client))

        return checks

    def _check_cluster_operators(self, client: ClusterClient) -> HealthCheck:
        try:
            operators = client.list_cluster_operators()
        except (AccessDeniedError, ClusterUnavailableError) as exc:
            return _platform_check(
                "cluster_operators",
                _status_from_error(exc),
                "Cluster operators",
                str(exc),
            )

        degraded = []
        for operator in operators:
            name = operator.get("metadata", {}).get("name", "unknown")
            reason = operator_degraded(operator)
            if reason:
                degraded.append(f"{name}: {reason}")

        if degraded:
            return _platform_check(
                "cluster_operators",
                "fail",
                "Cluster operators",
                f"{len(degraded)} operator(s) degraded",
                details="; ".join(degraded[:5]),
            )
        return _platform_check(
            "cluster_operators",
            "pass",
            "Cluster operators",
            f"All {len(operators)} operator(s) healthy",
        )

    def _check_nodes(self, client: ClusterClient) -> HealthCheck:
        try:
            nodes = client.list_nodes()
        except (AccessDeniedError, ClusterUnavailableError) as exc:
            return _platform_check(
                "nodes",
                _status_from_error(exc),
                "Nodes",
                str(exc),
            )

        not_ready = []
        for node in nodes:
            name = node.get("metadata", {}).get("name", "unknown")
            reason = node_not_ready(node)
            if reason:
                not_ready.append(f"{name}: {reason}")

        if not_ready:
            return _platform_check(
                "nodes",
                "fail",
                "Nodes",
                f"{len(not_ready)} node(s) not Ready",
                details="; ".join(not_ready[:5]),
            )
        return _platform_check(
            "nodes",
            "pass",
            "Nodes",
            f"All {len(nodes)} node(s) Ready",
        )

    def _check_cluster_version(self, client: ClusterClient) -> HealthCheck:
        try:
            version_obj = client.get_cluster_version()
        except (AccessDeniedError, ClusterUnavailableError) as exc:
            return _platform_check(
                "cluster_version",
                _status_from_error(exc),
                "Cluster version / upgrade",
                str(exc),
            )

        upgrade = cluster_upgrade_in_progress(version_obj)
        if upgrade:
            return _platform_check(
                "cluster_version",
                "warn",
                "Cluster version / upgrade",
                upgrade,
            )
        desired = version_obj.get("status", {}).get("desired", {}).get("version", "unknown")
        return _platform_check(
            "cluster_version",
            "pass",
            "Cluster version / upgrade",
            f"Cluster version {desired}; no upgrade in progress",
        )

    def _namespace_checks(self, client: ClusterClient, namespace: str) -> list[HealthCheck]:
        return [
            self._check_pods(client, namespace),
            self._check_deployments(client, namespace),
            self._check_events(client, namespace),
        ]

    def _check_pods(self, client: ClusterClient, namespace: str) -> HealthCheck:
        try:
            pods = client.list_pods(namespace)
        except (AccessDeniedError, ClusterUnavailableError) as exc:
            return _namespace_check(
                f"{namespace}:pods",
                namespace,
                _status_from_error(exc),
                "Pods",
                str(exc),
            )

        failing = []
        for pod in pods:
            name = pod.get("metadata", {}).get("name", "unknown")
            reason = pod_failure_reason(pod)
            if reason:
                failing.append(f"{name} ({reason})")

        if failing:
            return _namespace_check(
                f"{namespace}:pods",
                namespace,
                "fail",
                "Pods",
                f"{len(failing)} failing pod(s)",
                details="; ".join(failing[:8]),
            )
        return _namespace_check(
            f"{namespace}:pods",
            namespace,
            "pass",
            "Pods",
            f"All {len(pods)} pod(s) healthy",
        )

    def _check_deployments(self, client: ClusterClient, namespace: str) -> HealthCheck:
        try:
            deployments = client.list_deployments(namespace)
        except (AccessDeniedError, ClusterUnavailableError) as exc:
            return _namespace_check(
                f"{namespace}:deployments",
                namespace,
                _status_from_error(exc),
                "Deployments",
                str(exc),
            )

        mismatched = []
        for deployment in deployments:
            name = deployment.get("metadata", {}).get("name", "unknown")
            detail = deployment_replica_mismatch(deployment)
            if detail:
                mismatched.append(f"{name} ({detail})")

        if mismatched:
            return _namespace_check(
                f"{namespace}:deployments",
                namespace,
                "fail",
                "Deployments",
                f"{len(mismatched)} deployment(s) not fully ready",
                details="; ".join(mismatched[:5]),
            )
        if not deployments:
            return _namespace_check(
                f"{namespace}:deployments",
                namespace,
                "pass",
                "Deployments",
                "No deployments in namespace",
            )
        return _namespace_check(
            f"{namespace}:deployments",
            namespace,
            "pass",
            "Deployments",
            f"All {len(deployments)} deployment(s) ready",
        )

    def _check_events(self, client: ClusterClient, namespace: str) -> HealthCheck:
        try:
            events = client.list_events(namespace)
        except (AccessDeniedError, ClusterUnavailableError) as exc:
            return _namespace_check(
                f"{namespace}:events",
                namespace,
                _status_from_error(exc),
                "Recent events",
                str(exc),
            )

        warnings = []
        for event in events:
            event_type = event.get("type", "")
            reason = event.get("reason", "")
            if event_type != "Warning" and reason not in _WARNING_EVENT_REASONS:
                continue
            involved = event.get("involvedObject") or event.get("involved_object") or {}
            name = involved.get("name", "unknown")
            message = (event.get("message") or reason)[:120]
            warnings.append(f"{name}: {message}")

        if warnings:
            return _namespace_check(
                f"{namespace}:events",
                namespace,
                "warn",
                "Recent events",
                f"{len(warnings)} warning event(s)",
                details="; ".join(warnings[:5]),
            )
        return _namespace_check(
            f"{namespace}:events",
            namespace,
            "pass",
            "Recent events",
            "No recent warning events",
        )

    def _unavailable_report(self, message: str) -> HealthReport:
        check = HealthCheck(
            id="connection",
            category="platform",
            status="unavailable",
            summary=message,
            details=None,
            namespace=None,
        )
        return HealthReport(
            generated_at=utc_now_iso(),
            connection_mode=app_config.CONNECTION_MODE,
            cluster_version=None,
            checks=[check],
            summary=summarize_checks([check]),
        )


def _namespaces_to_scan(namespace_filter: str | None) -> list[str]:
    if namespace_filter:
        return [namespace_filter]
    if app_config.WATCH_NAMESPACES:
        return list(app_config.WATCH_NAMESPACES)
    return []


def _status_from_error(exc: Exception) -> CheckStatus:
    if isinstance(exc, AccessDeniedError):
        return "no_access"
    return "unavailable"


def _platform_check(
    check_id: str,
    status: CheckStatus,
    title: str,
    summary: str,
    *,
    details: str | None = None,
) -> HealthCheck:
    return HealthCheck(
        id=check_id,
        category="platform",
        status=status,
        summary=f"{title}: {summary}",
        details=details,
        namespace=None,
    )


def _namespace_check(
    check_id: str,
    namespace: str,
    status: CheckStatus,
    title: str,
    summary: str,
    *,
    details: str | None = None,
) -> HealthCheck:
    return HealthCheck(
        id=check_id,
        category="namespace",
        status=status,
        summary=f"{title}: {summary}",
        details=details,
        namespace=namespace,
    )
