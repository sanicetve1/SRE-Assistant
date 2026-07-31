"""Phase AE5 — namespace guards + node conditions + events (TC-AE5-*)."""

from __future__ import annotations

from app.scanner.enrichment.namespace_guards import (
    build_events,
    build_limitrange_group,
    build_node_conditions,
    build_quota_group,
)


def test_quota_group_items():  # TC-AE5-01
    read = (
        "ok",
        [
            {
                "metadata": {"name": "team-quota"},
                "status": {"hard": {"requests.cpu": "4", "limits.memory": "8Gi"}, "used": {"requests.cpu": "2"}},
            }
        ],
        None,
    )
    grp = build_quota_group(read)
    assert grp.state == "ok"
    assert grp.items[0].name == "team-quota"
    assert "CPU req 2/4" in (grp.items[0].detail or "")
    assert len(grp.items[0].metrics) >= 1
    cpu = next(m for m in grp.items[0].metrics if m.key == "requests.cpu")
    assert cpu.label == "CPU requests"
    assert cpu.used == "2"
    assert cpu.hard == "4"
    assert cpu.pct == 50.0


def test_quota_group_empty():  # TC-AE5-02
    grp = build_quota_group(("ok", [], None))
    assert grp.state == "not_used"


def test_quota_group_denied():  # TC-AE5-03
    grp = build_quota_group(("rbac_denied", None, "forbidden"))
    assert grp.state == "rbac_denied"
    assert grp.note == "forbidden"


def test_limitrange_group():  # TC-AE5-04
    read = ("ok", [{"metadata": {"name": "lr"}, "spec": {"limits": [{"type": "Container"}]}}], None)
    grp = build_limitrange_group(read)
    assert grp.state == "ok"
    assert "Container" in (grp.items[0].detail or "")


def _pod_on(node: str) -> dict:
    return {"metadata": {"name": "p"}, "spec": {"nodeName": node}, "status": {}}


def test_node_ready():  # TC-AE5-05
    read = ("ok", [{"metadata": {"name": "n1"}, "status": {"conditions": [{"type": "Ready", "status": "True"}]}}], None)
    nodes, state = build_node_conditions([_pod_on("n1")], read)
    assert state == "ok"
    assert nodes[0].ready is True
    assert nodes[0].issues == []


def test_node_memory_pressure():  # TC-AE5-06
    read = (
        "ok",
        [
            {
                "metadata": {"name": "n1"},
                "status": {
                    "conditions": [
                        {"type": "Ready", "status": "True"},
                        {"type": "MemoryPressure", "status": "True"},
                    ]
                },
            }
        ],
        None,
    )
    nodes, state = build_node_conditions([_pod_on("n1")], read)
    assert "MemoryPressure" in nodes[0].issues


def test_nodes_denied():  # TC-AE5-07
    nodes, state = build_node_conditions([_pod_on("n1")], ("rbac_denied", None, "forbidden"))
    assert state == "rbac_denied"
    assert nodes == []


def test_events_ordered_capped():  # TC-AE5-08
    events = [
        {"reason": "A", "message": "m1", "lastTimestamp": "2026-01-01T00:00:00Z", "involvedObject": {"name": "p1"}},
        {"reason": "B", "message": "m2", "lastTimestamp": "2026-01-03T00:00:00Z", "involvedObject": {"name": "p1"}},
        {"reason": "C", "message": "m3", "lastTimestamp": "2026-01-02T00:00:00Z", "involvedObject": {"name": "p1"}},
    ]
    out = build_events(events, limit=2)
    assert len(out) == 2
    assert out[0].reason == "B"  # newest first
    assert out[1].reason == "C"


def test_scanner_flag_on_ae5(monkeypatch):  # TC-AE5-09
    from app.scanner.app_flows import AppFlowScanner
    from tests.phase12.fake_cluster import NS, FakeClusterClient

    route = {
        "metadata": {"name": "web", "namespace": NS},
        "spec": {"host": "web.example.com", "to": {"kind": "Service", "name": "web"}},
        "status": {"ingress": [{"conditions": [{"type": "Admitted", "status": "True"}]}]},
    }
    service = {"metadata": {"name": "web", "namespace": NS}, "spec": {"selector": {"app": "web"}, "ports": [{"port": 8080}]}}
    pod = {
        "metadata": {"name": "web-1", "namespace": NS, "labels": {"app": "web"}},
        "spec": {"node_name": "n1", "containers": [{"name": "app"}]},
        "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]},
    }
    ev = {"type": "Warning", "reason": "BackOff", "message": "restarting", "lastTimestamp": "2026-01-01T00:00:00Z", "involvedObject": {"name": "web-1"}}
    client = FakeClusterClient(
        routes=[route],
        services=[service],
        endpoints=[{"metadata": {"name": "web", "namespace": NS}, "subsets": [{"addresses": [{"ip": "1.1.1.1"}]}]}],
        pods=[pod],
        events=[ev],
        resource_quotas=[{"metadata": {"name": "team-quota", "namespace": NS}, "status": {"hard": {"pods": "10"}}}],
        limit_ranges=[{"metadata": {"name": "lr", "namespace": NS}, "spec": {"limits": [{"type": "Container"}]}}],
        deny_nodes=True,  # namespaced user cannot read nodes
    )
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)

    report = AppFlowScanner(client).run()
    web = next(a for a in report.apps if a.app == "web")
    assert web.enrichment is not None
    kinds = {g.kind: g for g in web.enrichment.resources}
    assert kinds["ResourceQuota"].state == "ok"
    assert kinds["LimitRange"].state == "ok"
    assert web.enrichment.nodes_state == "rbac_denied"
    assert web.enrichment.nodes == []
    assert len(web.enrichment.events) == 1
    assert web.enrichment.events[0].reason == "BackOff"
