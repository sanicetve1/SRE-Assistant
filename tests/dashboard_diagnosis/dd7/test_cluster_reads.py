"""Unit tests for cluster-backed live reads (RP3)."""

from __future__ import annotations

from app.agentic_diag.cluster_reads import cluster_call_tool


class _FakeClient:
    def list_pods(self, namespace: str):
        return [
            {
                "metadata": {"name": "sre-crashloop-abc", "namespace": namespace, "labels": {"app": "sre-crashloop"}},
                "status": {
                    "phase": "Running",
                    "containerStatuses": [
                        {
                            "name": "app",
                            "ready": False,
                            "state": {"waiting": {"reason": "CrashLoopBackOff", "message": "back-off"}},
                            "lastState": {"terminated": {"exitCode": 1, "reason": "Error"}},
                        }
                    ],
                },
            }
        ]

    def get_pod(self, namespace: str, name: str):
        return self.list_pods(namespace)[0]

    def read_pod_logs(self, namespace, pod_name, *, container=None, tail_lines=50, previous=False):
        if previous:
            return "FATAL: cannot connect to database\nexit status 1"
        return "current log empty"

    def list_events(self, namespace: str):
        return [{"type": "Warning", "reason": "BackOff", "message": "Back-off restarting"}]

    def list_deployments(self, namespace: str):
        return [
            {
                "metadata": {"name": "sre-crashloop", "namespace": namespace},
                "spec": {"template": {"spec": {"containers": [{"name": "app", "image": "busybox"}]}}},
            }
        ]

    def list_services(self, namespace: str):
        return [{"metadata": {"name": "sre-crashloop"}, "spec": {"selector": {"app": "sre-crashloop"}}}]

    def list_endpoints(self, namespace: str):
        return [{"metadata": {"name": "sre-crashloop"}, "subsets": []}]

    def list_secrets(self, namespace: str):
        return [{"metadata": {"name": "pull-secret"}, "type": "kubernetes.io/dockerconfigjson", "data": {"x": "y"}}]

    def list_config_maps(self, namespace: str):
        return []


def test_cluster_pods_log_prefers_previous():
    out = cluster_call_tool(
        "pods_log",
        {"name": "sre-crashloop-abc", "namespace": "ns"},
        client_factory=_FakeClient,
    )
    assert "FATAL" in out


def test_cluster_pods_list_and_get():
    listed = cluster_call_tool(
        "pods_list", {"namespace": "ns"}, client_factory=_FakeClient
    )
    assert listed["items"]
    got = cluster_call_tool(
        "pods_get",
        {"name": "sre-crashloop-abc", "namespace": "ns"},
        client_factory=_FakeClient,
    )
    assert got["metadata"]["name"] == "sre-crashloop-abc"


def test_cluster_resources_get_deployment():
    dep = cluster_call_tool(
        "resources_get",
        {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "name": "sre-crashloop",
            "namespace": "ns",
        },
        client_factory=_FakeClient,
    )
    assert dep["metadata"]["name"] == "sre-crashloop"
