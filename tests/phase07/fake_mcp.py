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
            return json.dumps(POD_LIST)
        if name == "resources_list":
            if arguments.get("kind") == "Pod":
                return json.dumps(POD_LIST)
            return json.dumps({"items": []})
        if name == "pods_get":
            if arguments.get("name") == "payment-service-xyz":
                return json.dumps(PAYMENT_POD)
            return json.dumps(FAILING_POD)
        if name == "events_list":
            return json.dumps(EVENT_LIST)
        if name == "pods_delete":
            return json.dumps({"deleted": True})
        raise RuntimeError(f"Unknown fake tool '{name}'")
