"""Thin Kubernetes API wrapper for health scanner checks."""

from __future__ import annotations

from typing import Any

from kubernetes import client as k8s_client
from kubernetes.client.rest import ApiException

from app.connection.errors import AccessDeniedError, ClusterUnavailableError

_FAILING_WAITING_REASONS = frozenset(
    {
        "CrashLoopBackOff",
        "ImagePullBackOff",
        "ErrImagePull",
        "Error",
        "OOMKilled",
        "CreateContainerConfigError",
        "InvalidImageName",
    }
)


class OCPClient:
    """Read-only cluster API access with typed helpers."""

    def __init__(self, api_client: k8s_client.ApiClient, *, mode: str) -> None:
        self.mode = mode
        self._api_client = api_client
        self._core = k8s_client.CoreV1Api(api_client)
        self._apps = k8s_client.AppsV1Api(api_client)
        self._custom = k8s_client.CustomObjectsApi(api_client)
        self._autoscaling = k8s_client.AutoscalingV2Api(api_client)
        self._networking = k8s_client.NetworkingV1Api(api_client)
        self._policy = k8s_client.PolicyV1Api(api_client)
        self._rbac = k8s_client.RbacAuthorizationV1Api(api_client)

    def get_cluster_version(self) -> dict[str, Any]:
        try:
            return self._custom.get_cluster_custom_object(
                group="config.openshift.io",
                version="v1",
                plural="clusterversions",
                name="version",
            )
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_cluster_operators(self) -> list[dict[str, Any]]:
        try:
            result = self._custom.list_cluster_custom_object(
                group="config.openshift.io",
                version="v1",
                plural="clusteroperators",
            )
            return list(result.get("items", []))
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_ingress_controllers(self) -> list[dict[str, Any]]:
        """List OpenShift IngressController objects (operator.openshift.io)."""
        try:
            result = self._custom.list_namespaced_custom_object(
                group="operator.openshift.io",
                version="v1",
                namespace="openshift-ingress-operator",
                plural="ingresscontrollers",
            )
            return list(result.get("items", []))
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_nodes(self) -> list[dict[str, Any]]:
        try:
            result = self._core.list_node()
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_pods(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_pod(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_deployments(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._apps.list_namespaced_deployment(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_events(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_event(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def get_pod(self, namespace: str, name: str) -> dict[str, Any]:
        try:
            return _obj_to_dict(self._core.read_namespaced_pod(name=name, namespace=namespace))
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def read_pod_logs(
        self,
        namespace: str,
        pod_name: str,
        *,
        container: str | None = None,
        tail_lines: int = 50,
        previous: bool = False,
    ) -> str:
        """Read recent pod logs for startup triage."""
        try:
            raw = self._core.read_namespaced_pod_log(
                name=pod_name,
                namespace=namespace,
                container=container,
                tail_lines=tail_lines,
                timestamps=False,
                previous=previous,
            )
            if isinstance(raw, (bytes, bytearray)):
                return raw.decode("utf-8", errors="replace")
            return str(raw or "")
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_services(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_service(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_endpoints(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_endpoints(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_statefulsets(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._apps.list_namespaced_stateful_set(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_replica_sets(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._apps.list_namespaced_replica_set(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_routes(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._custom.list_namespaced_custom_object(
                group="route.openshift.io",
                version="v1",
                namespace=namespace,
                plural="routes",
            )
            return list(result.get("items", []))
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_config_maps(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_config_map(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_secrets(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_secret(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_persistent_volume_claims(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_persistent_volume_claim(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_network_policies(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._networking.list_namespaced_network_policy(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_pod_disruption_budgets(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._policy.list_namespaced_pod_disruption_budget(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_role_bindings(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._rbac.list_namespaced_role_binding(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_resource_quotas(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_resource_quota(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_limit_ranges(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._core.list_namespaced_limit_range(namespace=namespace)
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_horizontal_pod_autoscalers(self, namespace: str) -> list[dict[str, Any]]:
        try:
            result = self._autoscaling.list_namespaced_horizontal_pod_autoscaler(
                namespace=namespace
            )
            return [_obj_to_dict(item) for item in result.items]
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def scale_workload(
        self, namespace: str, kind: str, name: str, replicas: int
    ) -> None:
        """E7 — patch Deployment/StatefulSet scale (allowlisted approve-execute)."""
        body = {"spec": {"replicas": int(replicas)}}
        try:
            if kind == "StatefulSet":
                self._apps.patch_namespaced_stateful_set_scale(
                    name, namespace, {"spec": {"replicas": int(replicas)}}
                )
            else:
                self._apps.patch_namespaced_deployment_scale(
                    name, namespace, {"spec": {"replicas": int(replicas)}}
                )
        except Exception:
            if kind == "StatefulSet":
                self._apps.patch_namespaced_stateful_set(name, namespace, body)
            else:
                self._apps.patch_namespaced_deployment(name, namespace, body)

    def delete_pod(self, namespace: str, name: str) -> None:
        try:
            self._core.delete_namespaced_pod(name=name, namespace=namespace)
        except ApiException as exc:
            raise _map_api_exception(exc) from exc

    def list_pod_metrics(self, namespace: str) -> list[dict[str, Any]]:
        """Live pod usage from metrics.k8s.io/v1beta1.

        RBAC (401/403) → :class:`AccessDeniedError`; anything else (404 when the
        metrics API / metrics-server is absent, 503, timeouts) →
        :class:`ClusterUnavailableError`. Callers treat the latter as
        "metrics unavailable" rather than an error.
        """
        try:
            result = self._custom.list_namespaced_custom_object(
                group="metrics.k8s.io",
                version="v1beta1",
                namespace=namespace,
                plural="pods",
            )
            return list(result.get("items", []))
        except ApiException as exc:
            if exc.status in {401, 403}:
                body = (
                    (exc.body or b"").decode(errors="replace")
                    if isinstance(exc.body, bytes)
                    else str(exc.body or "")
                )
                raise AccessDeniedError(body or f"HTTP {exc.status}") from exc
            raise ClusterUnavailableError(
                f"metrics.k8s.io HTTP {exc.status}: {exc.reason}"
            ) from exc

    def server_version(self) -> str | None:
        try:
            version_api = k8s_client.VersionApi(self._api_client)
            info = version_api.get_code()
            return getattr(info, "git_version", None) or str(info)
        except ApiException as exc:
            raise _map_api_exception(exc) from exc
        except Exception as exc:
            raise ClusterUnavailableError(str(exc)) from exc


def pod_failure_reason(pod: dict[str, Any]) -> str | None:
    """Return a failing waiting/terminated reason or bad phase for a pod."""
    status = pod.get("status", {})
    phase = status.get("phase", "")
    if phase in {"Failed", "Unknown"}:
        return phase

    container_statuses = (
        status.get("containerStatuses")
        or status.get("container_statuses")
        or []
    )
    for cs in container_statuses:
        state = cs.get("state") or {}
        waiting = state.get("waiting") or {}
        if waiting.get("reason") in _FAILING_WAITING_REASONS:
            return waiting["reason"]
        terminated = state.get("terminated") or {}
        if terminated.get("reason") in _FAILING_WAITING_REASONS:
            return terminated["reason"]

    # List API may omit container statuses; Pending + not ready is a soft signal.
    if phase == "Pending":
        for condition in status.get("conditions", []):
            if condition.get("type") == "Ready" and condition.get("status") == "False":
                return condition.get("reason") or "Pending"
    return None


def deployment_replica_mismatch(deployment: dict[str, Any]) -> str | None:
    spec = deployment.get("spec", {})
    status = deployment.get("status", {})
    desired = spec.get("replicas", 0)
    ready = status.get("readyReplicas", 0) or 0
    available = status.get("availableReplicas", 0) or 0
    if desired > 0 and (ready < desired or available < desired):
        return f"desired={desired}, ready={ready}, available={available}"
    return None


def operator_degraded(operator: dict[str, Any]) -> str | None:
    status = operator.get("status", {})
    for condition in status.get("conditions", []):
        if condition.get("type") == "Degraded" and condition.get("status") == "True":
            return condition.get("message") or condition.get("reason") or "Degraded"
    return None


def node_not_ready(node: dict[str, Any]) -> str | None:
    for condition in node.get("status", {}).get("conditions", []):
        if condition.get("type") == "Ready" and condition.get("status") != "True":
            return condition.get("message") or condition.get("reason") or "NotReady"
    return None


def cluster_upgrade_in_progress(version_obj: dict[str, Any]) -> str | None:
    status = version_obj.get("status", {})
    for condition in status.get("conditions", []):
        if condition.get("type") == "Progressing" and condition.get("status") == "True":
            return condition.get("message") or "Cluster upgrade in progress"
    desired = status.get("desired", {})
    history = status.get("history", [])
    if desired and history:
        current = history[0].get("version") if history else None
        target = desired.get("version")
        if current and target and current != target:
            return f"Upgrade {current} -> {target}"
    return None


def _obj_to_dict(obj: Any) -> dict[str, Any]:
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return dict(obj)


def _map_api_exception(exc: ApiException) -> Exception:
    if exc.status in {401, 403}:
        body = (exc.body or b"").decode(errors="replace") if isinstance(exc.body, bytes) else str(exc.body or "")
        return AccessDeniedError(body or f"HTTP {exc.status}")
    if exc.status == 404:
        return AccessDeniedError(f"Resource not found (HTTP 404)")
    return ClusterUnavailableError(f"Kubernetes API error HTTP {exc.status}: {exc.reason}")
