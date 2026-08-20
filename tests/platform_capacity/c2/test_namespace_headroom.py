"""Phase C2 — namespace scheduling headroom."""

from __future__ import annotations

from app.scanner.app_flows import _aggregate_cluster_capacity, _build_namespace_platform_summary
from app.scanner.enrichment.platform_capacity import build_namespace_capacity


def _node_read(cpu_alloc: str = "8", mem_alloc: str = "32Gi"):
    return (
        "ok",
        [
            {
                "metadata": {"name": "n1"},
                "status": {
                    "capacity": {"cpu": cpu_alloc, "memory": mem_alloc},
                    "allocatable": {"cpu": cpu_alloc, "memory": mem_alloc},
                },
            }
        ],
        None,
    )


def test_headroom_aggregation_three_nodes():
    nodes_read = (
        "ok",
        [
            {
                "metadata": {"name": f"n{i}"},
                "status": {
                    "capacity": {"cpu": "8", "memory": "32Gi"},
                    "allocatable": {"cpu": "8", "memory": "32Gi"},
                },
            }
            for i in range(3)
        ],
        None,
    )
    pods = [
        {
            "metadata": {"name": "p1"},
            "spec": {
                "containers": [
                    {"name": "c", "resources": {"requests": {"cpu": "20", "memory": "8Gi"}}}
                ]
            },
            "status": {"phase": "Running"},
        }
    ]
    cap = build_namespace_capacity(pods=pods, events=[], node_read=nodes_read)
    assert cap is not None
    assert cap.state == "ok"
    assert cap.node_count == 3
    assert cap.allocatable_cpu_cores == 24.0
    assert cap.requested_cpu_cores == 20.0
    assert cap.cpu_headroom_pct == round((24 - 20) / 24 * 100, 1)


def test_unschedulable_pod_count():
    pods = [
        {"metadata": {"name": "pending-1"}, "spec": {"containers": []}, "status": {"phase": "Pending"}},
    ]
    events = [
        {
            "involvedObject": {"name": "pending-1"},
            "reason": "FailedScheduling",
            "message": "0/3 nodes are available: insufficient cpu",
        }
    ]
    cap = build_namespace_capacity(pods=pods, events=events, node_read=_node_read())
    assert cap is not None
    assert cap.unschedulable_pods == 1


def test_rbac_denied_capacity_state():
    cap = build_namespace_capacity(pods=[], events=[], node_read=("rbac_denied", None, "denied"))
    assert cap is not None
    assert cap.state == "rbac_denied"


def test_namespace_platform_summary_includes_capacity():
    class Ctx:
        reads = {
            "_nodes": _node_read(),
            "NetworkPolicy": ("ok", [], None),
            "ResourceQuota": None,
            "LimitRange": None,
        }

    summary = _build_namespace_platform_summary("demo", Ctx(), 1, [], [])
    assert summary.capacity is not None
    assert summary.capacity.state == "ok"


def test_namespace_platform_summary_flag_off():
    summary = _build_namespace_platform_summary("demo", None, 1, [], [])
    assert summary.capacity is None


def test_aggregate_cluster_capacity():
    from app.schemas.apps import NamespaceCapacity, NamespacePlatformSummary

    s1 = NamespacePlatformSummary(
        namespace="a",
        capacity=NamespaceCapacity(
            node_count=2,
            allocatable_cpu_cores=16,
            requested_cpu_cores=4,
            cpu_headroom_pct=75,
            state="ok",
        ),
    )
    s2 = NamespacePlatformSummary(
        namespace="b",
        capacity=NamespaceCapacity(
            node_count=1,
            allocatable_cpu_cores=8,
            requested_cpu_cores=2,
            cpu_headroom_pct=75,
            state="ok",
        ),
    )
    cluster = _aggregate_cluster_capacity([s1, s2])
    assert cluster is not None
    assert cluster.node_count == 2
    assert cluster.allocatable_cpu_cores == 16
    assert cluster.requested_cpu_cores == 6
