"""Fake Kubernetes client for Phase 12 dashboard tests."""

from __future__ import annotations

from app.connection.errors import AccessDeniedError, ClusterUnavailableError

FAILING_POD = {
    "metadata": {"name": "test-imagepull", "namespace": "sanicetve1-dev"},
    "status": {
        "phase": "Pending",
        "containerStatuses": [
            {
                "name": "app",
                "ready": False,
                "state": {"waiting": {"reason": "ImagePullBackOff"}},
            }
        ],
    },
}

HEALTHY_POD = {
    "metadata": {"name": "test-healthy", "namespace": "sanicetve1-dev"},
    "status": {
        "phase": "Running",
        "containerStatuses": [
            {"name": "app", "ready": True, "state": {"running": {}}},
        ],
    },
}

BUILD_POD = {
    "metadata": {"name": "test-quarkus-build", "namespace": "sanicetve1-dev"},
    "status": {"phase": "Completed"},
}

WARNING_EVENT = {
    "type": "Warning",
    "reason": "Failed",
    "message": 'Failed to pull image "registry.example.invalid:tag"',
    "involvedObject": {"kind": "Pod", "name": "test-imagepull", "namespace": "sanicetve1-dev"},
}

NS = "sanicetve1-dev"

FLOW_HEALTHY_ROUTE = {
    "metadata": {
        "name": "flow-healthy",
        "namespace": NS,
        "labels": {"demo.ocp-agent.io/scenario": "healthy"},
    },
    "spec": {"host": "flow-healthy.apps.example.com", "to": {"kind": "Service", "name": "flow-healthy"}},
    "status": {"ingress": [{"conditions": [{"type": "Admitted", "status": "True"}]}]},
}

FLOW_HEALTHY_SERVICE = {
    "metadata": {"name": "flow-healthy", "namespace": NS},
    "spec": {"selector": {"app": "flow-healthy"}, "ports": [{"port": 8080}]},
}

FLOW_HEALTHY_ENDPOINTS = {
    "metadata": {"name": "flow-healthy", "namespace": NS},
    "subsets": [{"addresses": [{"ip": "10.0.0.1"}, {"ip": "10.0.0.2"}], "notReadyAddresses": []}],
}

FLOW_HEALTHY_PODS = [
    {
        "metadata": {"name": "flow-healthy-aaa", "namespace": NS, "labels": {"app": "flow-healthy"}},
        "spec": {"node_name": "ip-10-0-88-10"},
        "status": {
            "phase": "Running",
            "conditions": [{"type": "Ready", "status": "True"}],
            "containerStatuses": [{"name": "app", "ready": True, "state": {"running": {}}}],
        },
    },
    {
        "metadata": {"name": "flow-healthy-bbb", "namespace": NS, "labels": {"app": "flow-healthy"}},
        "spec": {"node_name": "ip-10-0-88-11"},
        "status": {
            "phase": "Running",
            "conditions": [{"type": "Ready", "status": "True"}],
            "containerStatuses": [{"name": "app", "ready": True, "state": {"running": {}}}],
        },
    },
]

FLOW_BROKEN_ROUTE = {
    "metadata": {
        "name": "flow-broken",
        "namespace": NS,
        "labels": {"demo.ocp-agent.io/scenario": "misconfigured"},
    },
    "spec": {"host": "flow-broken.apps.example.com", "to": {"kind": "Service", "name": "flow-broken"}},
    "status": {"ingress": [{"conditions": [{"type": "Admitted", "status": "True"}]}]},
}

FLOW_BROKEN_SERVICE = {
    "metadata": {
        "name": "flow-broken",
        "namespace": NS,
        "labels": {"demo.ocp-agent.io/scenario": "misconfigured"},
    },
    "spec": {"selector": {"app": "flow-broken"}, "ports": [{"port": 8080}]},
}

FLOW_BROKEN_PODS = [
    {
        "metadata": {"name": "flow-broken-1", "namespace": NS, "labels": {"app": "flow-broken"}},
        "spec": {"node_name": "ip-10-0-88-10"},
        "status": {
            "phase": "Pending",
            "containerStatuses": [
                {
                    "name": "app",
                    "ready": False,
                    "state": {"waiting": {"reason": "CreateContainerConfigError"}},
                }
            ],
        },
    },
    {
        "metadata": {"name": "flow-broken-2", "namespace": NS, "labels": {"app": "flow-broken"}},
        "spec": {"node_name": "ip-10-0-88-10"},
        "status": {
            "phase": "Pending",
            "containerStatuses": [
                {
                    "name": "app",
                    "ready": False,
                    "state": {"waiting": {"reason": "CreateContainerConfigError"}},
                }
            ],
        },
    },
]


FLOW_BROKEN_EVENT = {
    "type": "Warning",
    "reason": "Failed",
    "message": "Error: couldn't find key DATABASE_URL in ConfigMap flow-broken-config",
    "involvedObject": {
        "kind": "Pod",
        "name": "flow-broken-1",
        "namespace": NS,
    },
}


class FakeClusterClient:
    mode = "external"

    def __init__(
        self,
        *,
        deny_operators: bool = True,
        deny_nodes: bool = True,
        deny_version: bool = True,
        pods: list[dict] | None = None,
        deployments: list[dict] | None = None,
        statefulsets: list[dict] | None = None,
        routes: list[dict] | None = None,
        services: list[dict] | None = None,
        endpoints: list[dict] | None = None,
        events: list[dict] | None = None,
        deny_events: bool = False,
        pod_metrics: list[dict] | None = None,
        deny_metrics: bool = False,
        no_metrics: bool = False,
        config_maps: list[dict] | None = None,
        secrets: list[dict] | None = None,
        pvcs: list[dict] | None = None,
        hpas: list[dict] | None = None,
        deny_secrets: bool = False,
        resource_quotas: list[dict] | None = None,
        limit_ranges: list[dict] | None = None,
        network_policies: list[dict] | None = None,
        pdbs: list[dict] | None = None,
        role_bindings: list[dict] | None = None,
        pod_logs: dict[str, str] | None = None,
        deny_pod_logs: bool = False,
        cluster_operators: list[dict] | None = None,
        ingress_controllers: list[dict] | None = None,
        deny_ingress_controllers: bool = False,
    ) -> None:
        self.deny_operators = deny_operators
        self.deny_nodes = deny_nodes
        self.deny_version = deny_version
        self.deny_events = deny_events
        self.pod_metrics = pod_metrics if pod_metrics is not None else []
        self.deny_metrics = deny_metrics
        self.no_metrics = no_metrics
        self.deny_ingress_controllers = deny_ingress_controllers
        self.cluster_operators = cluster_operators
        self.ingress_controllers = ingress_controllers if ingress_controllers is not None else []
        self.config_maps = config_maps if config_maps is not None else []
        self.secrets = secrets if secrets is not None else []
        self.pvcs = pvcs if pvcs is not None else []
        self.hpas = hpas if hpas is not None else []
        self.deny_secrets = deny_secrets
        self.resource_quotas = resource_quotas if resource_quotas is not None else []
        self.limit_ranges = limit_ranges if limit_ranges is not None else []
        self.network_policies = network_policies if network_policies is not None else []
        self.pdbs = pdbs if pdbs is not None else []
        self.role_bindings = role_bindings if role_bindings is not None else []
        self.pod_logs = pod_logs if pod_logs is not None else {}
        self.deny_pod_logs = deny_pod_logs
        self.pods = pods if pods is not None else [FAILING_POD, HEALTHY_POD, BUILD_POD]
        self.deployments = deployments if deployments is not None else []
        self.statefulsets = statefulsets if statefulsets is not None else []
        self.routes = routes if routes is not None else []
        self.services = services if services is not None else []
        self.endpoints = endpoints if endpoints is not None else []
        self.events = events if events is not None else [WARNING_EVENT]

    def server_version(self) -> str:
        return "v1.30.0+fake"

    def get_cluster_version(self) -> dict:
        if self.deny_version:
            raise AccessDeniedError("clusterversions forbidden")
        return {
            "status": {
                "desired": {"version": "4.16.0"},
                "conditions": [],
                "history": [{"version": "4.16.0"}],
            }
        }

    def list_cluster_operators(self) -> list[dict]:
        if self.deny_operators:
            raise AccessDeniedError("clusteroperators forbidden")
        if self.cluster_operators is not None:
            return list(self.cluster_operators)
        return [
            {
                "metadata": {"name": "console"},
                "status": {"conditions": [{"type": "Degraded", "status": "False"}]},
            }
        ]

    def list_ingress_controllers(self) -> list[dict]:
        if self.deny_ingress_controllers:
            raise AccessDeniedError("ingresscontrollers forbidden")
        return list(self.ingress_controllers)

    def list_nodes(self) -> list[dict]:
        if self.deny_nodes:
            raise AccessDeniedError("nodes forbidden")
        return [
            {
                "metadata": {"name": "node-1"},
                "status": {
                    "conditions": [{"type": "Ready", "status": "True"}],
                },
            }
        ]

    def list_pods(self, namespace: str) -> list[dict]:
        return [pod for pod in self.pods if pod["metadata"]["namespace"] == namespace]

    def list_deployments(self, namespace: str) -> list[dict]:
        return [
            dep
            for dep in self.deployments
            if dep.get("metadata", {}).get("namespace") == namespace
        ]

    def list_statefulsets(self, namespace: str) -> list[dict]:
        return [
            sts
            for sts in self.statefulsets
            if sts.get("metadata", {}).get("namespace") == namespace
        ]

    def list_routes(self, namespace: str) -> list[dict]:
        return [
            route
            for route in self.routes
            if route.get("metadata", {}).get("namespace") == namespace
        ]

    def list_services(self, namespace: str) -> list[dict]:
        return [
            svc
            for svc in self.services
            if svc.get("metadata", {}).get("namespace") == namespace
        ]

    def list_endpoints(self, namespace: str) -> list[dict]:
        return [
            ep
            for ep in self.endpoints
            if ep.get("metadata", {}).get("namespace") == namespace
        ]

    def list_pod_metrics(self, namespace: str) -> list[dict]:
        if self.deny_metrics:
            raise AccessDeniedError(
                '{"kind":"Status","status":"Failure","message":"forbidden","reason":"Forbidden","code":403}'
            )
        if self.no_metrics:
            raise ClusterUnavailableError("metrics.k8s.io HTTP 404: NotFound")
        return [
            m
            for m in self.pod_metrics
            if (m.get("metadata", {}) or {}).get("namespace", namespace) == namespace
        ]

    def _ns_filter(self, items: list[dict], namespace: str) -> list[dict]:
        return [
            it
            for it in items
            if (it.get("metadata", {}) or {}).get("namespace", namespace) == namespace
        ]

    def list_config_maps(self, namespace: str) -> list[dict]:
        return self._ns_filter(self.config_maps, namespace)

    def list_secrets(self, namespace: str) -> list[dict]:
        if self.deny_secrets:
            raise AccessDeniedError(
                '{"kind":"Status","status":"Failure","message":"secrets forbidden","reason":"Forbidden","code":403}'
            )
        return self._ns_filter(self.secrets, namespace)

    def list_persistent_volume_claims(self, namespace: str) -> list[dict]:
        return self._ns_filter(self.pvcs, namespace)

    def list_horizontal_pod_autoscalers(self, namespace: str) -> list[dict]:
        return self._ns_filter(self.hpas, namespace)

    def list_resource_quotas(self, namespace: str) -> list[dict]:
        return self._ns_filter(self.resource_quotas, namespace)

    def list_limit_ranges(self, namespace: str) -> list[dict]:
        return self._ns_filter(self.limit_ranges, namespace)

    def list_network_policies(self, namespace: str) -> list[dict]:
        return self._ns_filter(self.network_policies, namespace)

    def list_pod_disruption_budgets(self, namespace: str) -> list[dict]:
        return self._ns_filter(self.pdbs, namespace)

    def list_role_bindings(self, namespace: str) -> list[dict]:
        return self._ns_filter(self.role_bindings, namespace)

    def list_events(self, namespace: str) -> list[dict]:
        if self.deny_events:
            raise AccessDeniedError(
                '{"kind":"Status","status":"Failure","message":"Unauthorized","reason":"Unauthorized","code":401}'
            )
        return self.events

    def scale_workload(
        self, namespace: str, kind: str, name: str, replicas: int
    ) -> None:
        """E7 test hook — mutate in-memory Deployment/StatefulSet replicas."""
        items = self.deployments if kind == "Deployment" else self.statefulsets
        for item in items:
            meta = item.get("metadata") or {}
            if meta.get("name") == name and meta.get("namespace") == namespace:
                item.setdefault("spec", {})["replicas"] = int(replicas)
                item.setdefault("status", {})["readyReplicas"] = int(replicas)
                return
        raise KeyError(f"{kind}/{name} not found in {namespace}")

    def delete_pod(self, namespace: str, name: str) -> None:
        self.pods = [
            p
            for p in self.pods
            if not (
                (p.get("metadata") or {}).get("name") == name
                and (p.get("metadata") or {}).get("namespace") == namespace
            )
        ]

    def read_pod_logs(
        self,
        namespace: str,
        pod_name: str,
        *,
        container: str | None = None,
        tail_lines: int = 50,
    ) -> str:
        if self.deny_pod_logs:
            raise AccessDeniedError(
                '{"kind":"Status","status":"Failure","message":"pods/log forbidden","reason":"Forbidden","code":403}'
            )
        text = self.pod_logs.get(pod_name, "")
        if not text:
            return ""
        lines = text.splitlines()
        return "\n".join(lines[-tail_lines:])
