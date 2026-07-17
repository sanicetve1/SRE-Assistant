"""Phase AE2 — pod basics + rollout (TC-AE2-*)."""

from __future__ import annotations

from app.scanner.enrichment.pod_basics import build_pod_metrics
from app.scanner.enrichment.rollout import build_rollout


def test_requests_limits_camel():  # TC-AE2-01
    pod = {
        "metadata": {"name": "p1"},
        "spec": {
            "nodeName": "node-a",
            "containers": [
                {
                    "name": "app",
                    "resources": {
                        "requests": {"cpu": "100m", "memory": "128Mi"},
                        "limits": {"cpu": "500m", "memory": "512Mi"},
                    },
                }
            ],
        },
        "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]},
    }
    pm = build_pod_metrics(pod)
    c = pm.containers[0]
    assert c.cpu_request == "100m"
    assert c.cpu_limit == "500m"
    assert c.mem_request == "128Mi"
    assert c.mem_limit == "512Mi"


def test_restarts_snake_case():  # TC-AE2-02
    pod = {
        "metadata": {"name": "p1"},
        "spec": {"containers": [{"name": "app"}]},
        "status": {
            "phase": "Running",
            "container_statuses": [{"name": "app", "restart_count": 5}],
        },
    }
    pm = build_pod_metrics(pod)
    assert pm.containers[0].restarts == 5


def test_last_terminated_oom():  # TC-AE2-03
    pod = {
        "metadata": {"name": "p1"},
        "spec": {"containers": [{"name": "app"}]},
        "status": {
            "phase": "Running",
            "containerStatuses": [
                {
                    "name": "app",
                    "restartCount": 3,
                    "lastState": {"terminated": {"reason": "OOMKilled", "exitCode": 137}},
                }
            ],
        },
    }
    pm = build_pod_metrics(pod)
    assert pm.containers[0].last_terminated == "OOMKilled (exit 137)"


def test_status_only_container():  # TC-AE2-04
    pod = {
        "metadata": {"name": "p1"},
        "spec": {},  # no container spec
        "status": {
            "phase": "Running",
            "containerStatuses": [{"name": "sidecar", "restartCount": 1}],
        },
    }
    pm = build_pod_metrics(pod)
    assert len(pm.containers) == 1
    assert pm.containers[0].name == "sidecar"
    assert pm.containers[0].restarts == 1


def test_pod_identity():  # TC-AE2-05
    pod = {
        "metadata": {"name": "p1"},
        "spec": {"node_name": "node-x", "containers": [{"name": "app"}]},
        "status": {"phase": "Pending", "conditions": [{"type": "Ready", "status": "False"}]},
    }
    pm = build_pod_metrics(pod)
    assert pm.name == "p1"
    assert pm.phase == "Pending"
    assert pm.ready is False
    assert pm.node == "node-x"


def test_rollout_deployment_up_to_date():  # TC-AE2-06
    wl = {"spec": {"replicas": 2}, "status": {"readyReplicas": 2, "updatedReplicas": 2, "availableReplicas": 2}}
    r = build_rollout("Deployment", wl)
    assert r is not None
    assert r.desired == 2 and r.ready == 2
    assert "up to date" in (r.detail or "")


def test_rollout_scaled_zero():  # TC-AE2-07
    r = build_rollout("StatefulSet", {"spec": {"replicas": 0}, "status": {}})
    assert r is not None
    assert r.detail == "scaled to 0"


def test_rollout_in_progress():  # TC-AE2-08
    wl = {"spec": {"replicas": 3}, "status": {"readyReplicas": 1, "updatedReplicas": 1}}
    r = build_rollout("Deployment", wl)
    assert r is not None
    assert "rollout in progress" in (r.detail or "")


def test_rollout_none():  # TC-AE2-09
    assert build_rollout(None, None) is None


def _broken_client():
    from tests.phase12.fake_cluster import (
        FLOW_BROKEN_EVENT,
        FLOW_BROKEN_PODS,
        FLOW_BROKEN_ROUTE,
        FLOW_BROKEN_SERVICE,
        NS,
        FakeClusterClient,
    )

    client = FakeClusterClient(
        routes=[FLOW_BROKEN_ROUTE],
        services=[FLOW_BROKEN_SERVICE],
        endpoints=[],
        pods=FLOW_BROKEN_PODS,
        deployments=[
            {
                "metadata": {"name": "flow-broken", "namespace": NS},
                "spec": {"replicas": 2},
                "status": {"readyReplicas": 0},
            }
        ],
        events=[FLOW_BROKEN_EVENT],
    )
    return client, NS


def test_scanner_flag_off(monkeypatch):  # TC-AE2-10
    from app.scanner.app_flows import AppFlowScanner

    client, ns = _broken_client()
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [ns])
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", False)

    report = AppFlowScanner(client).run()
    broken = next(a for a in report.apps if a.app == "flow-broken")
    assert broken.enrichment is None


def test_scanner_flag_on(monkeypatch):  # TC-AE2-11
    from app.scanner.app_flows import AppFlowScanner

    client, ns = _broken_client()
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [ns])
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)

    report = AppFlowScanner(client).run()
    broken = next(a for a in report.apps if a.app == "flow-broken")
    assert broken.enrichment is not None
    assert len(broken.enrichment.pods) == 2
    assert broken.enrichment.rollout is not None
    assert broken.enrichment.rollout.desired == 2
