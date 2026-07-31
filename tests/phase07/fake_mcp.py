"""Fake MCP client with canned OpenShift pod data for Phase 7 tests.

No cluster or openshift-mcp-server process required.
"""

from typing import Any

# Minimal Pod JSON matching what pods_list / pods_get return
PAYMENT_POD = {
    "apiVersion": "v1",
    "kind": "Pod",
    "metadata": {"name": "payment-service-xyz", "namespace": "app-backend"},
    "spec": {
        "containers": [
            {
                "name": "payment",
                "resources": {
                    "requests": {"memory": "512Mi", "cpu": "100m"},
                    "limits": {"memory": "1Gi", "cpu": "500m"},
                },
            }
        ]
    },
    "status": {
        "phase": "Running",
        "containerStatuses": [
            {
                "name": "payment",
                "ready": True,
                "state": {"running": {"startedAt": "2026-07-14T10:00:00Z"}},
            }
        ],
    },
}

FAILING_POD = {
    "apiVersion": "v1",
    "kind": "Pod",
    "metadata": {"name": "redis-abc", "namespace": "app-backend"},
    "status": {
        "phase": "Running",
        "containerStatuses": [
            {
                "name": "redis",
                "ready": False,
                "state": {"waiting": {"reason": "CrashLoopBackOff", "message": "back-off"}},
            }
        ],
    },
}

POD_LIST = {"apiVersion": "v1", "kind": "List", "items": [FAILING_POD, PAYMENT_POD]}

CRASHLOOP_POD = FAILING_POD

IMAGE_PULL_POD = {
    "apiVersion": "v1",
    "kind": "Pod",
    "metadata": {"name": "api-gateway", "namespace": "app-backend"},
    "status": {
        "phase": "Pending",
        "containerStatuses": [
            {
                "name": "api",
                "ready": False,
                "state": {
                    "waiting": {
                        "reason": "ImagePullBackOff",
                        "message": "pull access denied",
                    }
                },
            }
        ],
    },
}

BUILD_POD_COMPLETED = {
    "apiVersion": "v1",
    "kind": "Pod",
    "metadata": {
        "name": "code-with-quarkus-1-build",
        "namespace": "sanicetve1-dev",
    },
    "status": {"phase": "Completed"},
}

QUARKUS_APP_POD = {
    "apiVersion": "v1",
    "kind": "Pod",
    "metadata": {
        "name": "code-with-quarkus-7fc9777bc7-vkdpp",
        "namespace": "sanicetve1-dev",
    },
    "status": {
        "phase": "Running",
        "containerStatuses": [
            {
                "name": "quarkus",
                "ready": True,
                "state": {"running": {"startedAt": "2026-07-14T10:00:00Z"}},
            }
        ],
    },
}

HEALTHY_POD_LIST = {
    "apiVersion": "v1",
    "kind": "List",
    "items": [BUILD_POD_COMPLETED, QUARKUS_APP_POD],
}

ALL_RUNNING_POD_LIST = {
    "apiVersion": "v1",
    "kind": "List",
    "items": [PAYMENT_POD, QUARKUS_APP_POD],
}

EVENT_LIST = {
    "items": [
        {
            "reason": "BackOff",
            "message": "Back-off limit exceeded",
            "involvedObject": {
                "kind": "Pod",
                "name": "redis-abc",
                "namespace": "app-backend",
            },
        }
    ]
}

# openshift-mcp-server returns kubectl table text for pods_list_in_namespace
SANICETVE1_POD_TABLE = """\
NAMESPACE        APIVERSION   KIND   NAME                 READY   STATUS             RESTARTS      AGE   IP            NODE                         NOMINATED NODE   READINESS GATES   LABELS
sanicetve1-dev   v1           Pod    test-healthy         1/1     Running            8 (41m ago)   8h    10.129.3.23   ip-10-0-88-10.ec2.internal   <none>           <none>            app=test-playbook,test-scenario=healthy
sanicetve1-dev   v1           Pod    test-imagepull       0/1     ImagePullBackOff   0             8h    10.129.3.24   ip-10-0-88-10.ec2.internal   <none>           <none>            app=test-playbook,test-scenario=imagepull
sanicetve1-dev   v1           Pod    test-quarkus-build   0/1     Completed          0             8h    10.129.3.25   ip-10-0-88-10.ec2.internal   <none>           <none>            app=test-playbook,test-scenario=build-completed
"""

FAKE_TOOLS = [
    {
        "name": "pods_list",
        "description": "List pods in a namespace",
        "inputSchema": {
            "type": "object",
            "properties": {"namespace": {"type": "string"}},
        },
    },
    {
        "name": "pods_get",
        "description": "Get a pod by name",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "namespace": {"type": "string"},
            },
            "required": ["name", "namespace"],
        },
    },
    {
        "name": "pods_delete",
        "description": "Delete a pod (blocked by policy)",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "events_list",
        "description": "List events in a namespace",
        "inputSchema": {
            "type": "object",
            "properties": {"namespace": {"type": "string"}},
        },
    },
    {
        "name": "pods_log",
        "description": "Get pod logs",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "namespace": {"type": "string"},
            },
        },
    },
    {
        "name": "resources_list",
        "description": "List namespaced resources",
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "kind": {"type": "string"},
            },
        },
    },
]


class FakeMCPClient:
    def __init__(self, tools: list[dict] | None = None) -> None:
        self.tools = tools or FAKE_TOOLS
        self.calls: list[tuple[str, dict]] = []

    async def list_tools(self) -> list[dict]:
        return list(self.tools)

    async def call_tool(self, name: str, arguments: dict) -> Any:
        import json

        self.calls.append((name, arguments))
        if name == "pods_list":
            ns = arguments.get("namespace")
            if ns == "sanicetve1-dev":
                return json.dumps(HEALTHY_POD_LIST)
            return json.dumps(POD_LIST)
        if name == "pods_list_in_namespace":
            ns = arguments.get("namespace")
            if ns == "sanicetve1-dev":
                return json.dumps(HEALTHY_POD_LIST)
            return json.dumps(POD_LIST)
        if name == "pods_get":
            if arguments.get("name") == "payment-service-xyz":
                return json.dumps(PAYMENT_POD)
            return json.dumps(FAILING_POD)
        if name == "events_list":
            return json.dumps(EVENT_LIST)
        if name == "pods_log":
            return "fake log line: CrashLoopBackOff back-off\nError: connection refused to db:5432"
        if name == "resources_get":
            kind = arguments.get("kind")
            nm = arguments.get("name") or "unknown"
            ns = arguments.get("namespace") or "default"
            if kind == "Service":
                return json.dumps(
                    {
                        "apiVersion": "v1",
                        "kind": "Service",
                        "metadata": {"name": nm, "namespace": ns},
                        "spec": {"selector": {"app": "wrong-label"}},
                    }
                )
            if kind == "Deployment":
                return json.dumps(
                    {
                        "apiVersion": "apps/v1",
                        "kind": "Deployment",
                        "metadata": {"name": nm, "namespace": ns},
                        "spec": {
                            "template": {
                                "spec": {
                                    "containers": [
                                        {"name": "app", "image": "quay.io/demo/missing:bad"}
                                    ]
                                }
                            }
                        },
                    }
                )
            if kind == "Endpoints":
                return json.dumps(
                    {
                        "apiVersion": "v1",
                        "kind": "Endpoints",
                        "metadata": {"name": nm, "namespace": ns},
                        "subsets": [],
                    }
                )
            return json.dumps(
                {
                    "apiVersion": arguments.get("apiVersion") or "v1",
                    "kind": kind or "Unknown",
                    "metadata": {"name": nm, "namespace": ns},
                }
            )
        if name == "resources_list":
            if arguments.get("kind") == "Pod":
                ns = arguments.get("namespace")
                if ns == "sanicetve1-dev":
                    return json.dumps(HEALTHY_POD_LIST)
                return json.dumps(POD_LIST)
            return json.dumps(
                {
                    "apiVersion": "v1",
                    "kind": "List",
                    "items": [
                        {
                            "kind": arguments.get("kind") or "Deployment",
                            "metadata": {
                                "name": "redis",
                                "namespace": arguments.get("namespace") or "app-backend",
                            },
                            "status": {"readyReplicas": 0, "replicas": 1},
                        }
                    ],
                }
            )
        if name == "pods_delete":
            return json.dumps({"deleted": True})
        raise RuntimeError(f"Unknown fake tool '{name}'")
