"""Phase C1 — node capacity parsing."""

from __future__ import annotations

from app.scanner.enrichment.platform_capacity import build_node_capacity


def test_build_node_capacity_parses_allocatable():
    read = (
        "ok",
        [
            {
                "metadata": {"name": "worker-1"},
                "status": {
                    "capacity": {"cpu": "8", "memory": "32Gi"},
                    "allocatable": {"cpu": "7500m", "memory": "30000Mi"},
                },
            }
        ],
        None,
    )
    nodes, state = build_node_capacity(read)
    assert state == "ok"
    assert len(nodes) == 1
    assert nodes[0].name == "worker-1"
    assert nodes[0].cpu_allocatable == "7500m"
    assert nodes[0].mem_allocatable == "30000Mi"
    assert nodes[0].cpu_allocatable_cores == 7.5
    assert nodes[0].mem_allocatable_bytes == 30000 * 1024 * 1024


def test_quantity_parser_m_and_gi():
    read = (
        "ok",
        [
            {
                "metadata": {"name": "n"},
                "status": {
                    "capacity": {"cpu": "4", "memory": "8Gi"},
                    "allocatable": {"cpu": "500m", "memory": "4Gi"},
                },
            }
        ],
        None,
    )
    nodes, _ = build_node_capacity(read)
    assert nodes[0].cpu_allocatable_cores == 0.5
    assert nodes[0].mem_allocatable_bytes == 4 * 1024**3


def test_build_node_capacity_rbac_denied():
    nodes, state = build_node_capacity(("rbac_denied", None, "forbidden"))
    assert nodes == []
    assert state == "rbac_denied"


def test_build_node_capacity_unavailable():
    nodes, state = build_node_capacity(None)
    assert nodes == []
    assert state == "unavailable"
