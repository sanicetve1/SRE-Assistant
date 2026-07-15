"""Fake Kubernetes client for Phase 12 dashboard tests."""

from __future__ import annotations

from app.connection.errors import AccessDeniedError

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
    ) -> None:
        self.deny_operators = deny_operators
        self.deny_nodes = deny_nodes
        self.deny_version = deny_version
        self.deny_events = deny_events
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
        return [
            {
                "metadata": {"name": "console"},
                "status": {"conditions": [{"type": "Degraded", "status": "False"}]},
            }
        ]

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

    def list_events(self, namespace: str) -> list[dict]:
        if self.deny_events:
            raise AccessDeniedError(
                '{"kind":"Status","status":"Failure","message":"Unauthorized","reason":"Unauthorized","code":401}'
            )
        return self.events
