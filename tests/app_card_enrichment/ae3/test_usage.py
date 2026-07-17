"""Phase AE3 — live usage parsing, merge, aggregate (TC-AE3-*)."""

from __future__ import annotations

import pytest

from app.connection.errors import AccessDeniedError
from app.scanner.enrichment.context import EnrichmentContext, build_context
from app.scanner.enrichment.pod_basics import build_pod_metrics
from app.scanner.enrichment.usage import (
    build_app_metrics,
    compute_pct,
    merge_usage,
    parse_cpu_millicores,
    parse_mem_bytes,
)


def test_cpu_millicores():  # TC-AE3-01/02/03
    assert parse_cpu_millicores("250m") == 250
    assert parse_cpu_millicores("1") == 1000
    assert parse_cpu_millicores("500000000n") == pytest.approx(500)
    assert parse_cpu_millicores(None) is None
    assert parse_cpu_millicores("junk") is None


def test_mem_bytes():  # TC-AE3-04/05
    assert parse_mem_bytes("128Mi") == 128 * 1024**2
    assert parse_mem_bytes("1Gi") == 1024**3
    assert parse_mem_bytes("1000") == 1000
    assert parse_mem_bytes(None) is None


def test_compute_pct():  # TC-AE3-06/07/08
    assert compute_pct(250, 500) == 50.0
    assert compute_pct(250, None, 1000) == 25.0  # fallback to request
    assert compute_pct(250, None, None) is None
    assert compute_pct(None, 500) is None


def _pod_with_limits():
    return build_pod_metrics(
        {
            "metadata": {"name": "app-1"},
            "spec": {
                "containers": [
                    {
                        "name": "app",
                        "resources": {"limits": {"cpu": "500m", "memory": "512Mi"}},
                    }
                ]
            },
            "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]},
        }
    )


def _ctx_ok():
    ctx = EnrichmentContext(namespace="ns")
    ctx.pod_metrics_state = "ok"
    ctx.pod_metrics = {
        "app-1": {
            "metadata": {"name": "app-1"},
            "containers": [{"name": "app", "usage": {"cpu": "250m", "memory": "256Mi"}}],
        }
    }
    return ctx


def test_merge_usage():  # TC-AE3-09
    pods = [_pod_with_limits()]
    merge_usage(pods, _ctx_ok())
    c = pods[0].containers[0]
    assert c.cpu_usage == "250m"
    assert c.cpu_pct == 50.0
    assert c.mem_pct == 50.0
    assert pods[0].metrics_state == "ok"


def test_build_app_metrics():  # TC-AE3-10
    pods = [_pod_with_limits()]
    ctx = _ctx_ok()
    merge_usage(pods, ctx)
    am = build_app_metrics(pods, ctx)
    assert am.pod_count == 1
    assert am.cpu_limit == "500m"
    assert am.cpu_pct == 50.0
    assert am.mem_pct == 50.0


def test_merge_usage_denied():  # TC-AE3-11
    pods = [_pod_with_limits()]
    ctx = EnrichmentContext(namespace="ns")
    ctx.pod_metrics_state = "rbac_denied"
    merge_usage(pods, ctx)
    assert pods[0].metrics_state == "rbac_denied"
    assert pods[0].containers[0].cpu_usage is None
    am = build_app_metrics(pods, ctx)
    assert am.metrics_state == "rbac_denied"


def test_build_context_denied():  # TC-AE3-11b
    class C:
        def list_pod_metrics(self, ns):
            raise AccessDeniedError("forbidden")

    ctx = build_context(C(), "ns")
    assert ctx.pod_metrics_state == "rbac_denied"


def test_build_context_no_metrics_missing_method():  # TC-AE3-12
    class C:
        pass

    ctx = build_context(C(), "ns")
    assert ctx.pod_metrics_state == "no_metrics"


def test_list_pod_metrics_403():  # TC-AE3-13
    from tests.phase12.fake_cluster import FakeClusterClient

    client = FakeClusterClient(deny_metrics=True)
    with pytest.raises(AccessDeniedError):
        client.list_pod_metrics("ns")


def test_scanner_flag_on_with_metrics(monkeypatch):  # TC-AE3-14
    from app.scanner.app_flows import AppFlowScanner
    from tests.phase12.fake_cluster import (
        FLOW_HEALTHY_ENDPOINTS,
        FLOW_HEALTHY_PODS,
        FLOW_HEALTHY_ROUTE,
        FLOW_HEALTHY_SERVICE,
        NS,
        FakeClusterClient,
    )

    pod_metrics = [
        {
            "metadata": {"name": "flow-healthy-aaa", "namespace": NS},
            "containers": [{"name": "app", "usage": {"cpu": "100m", "memory": "64Mi"}}],
        },
        {
            "metadata": {"name": "flow-healthy-bbb", "namespace": NS},
            "containers": [{"name": "app", "usage": {"cpu": "120m", "memory": "80Mi"}}],
        },
    ]
    # give pods a limit so pct is computable
    pods = []
    for p in FLOW_HEALTHY_PODS:
        p = {**p, "spec": {**p["spec"], "containers": [{"name": "app", "resources": {"limits": {"cpu": "500m", "memory": "256Mi"}}}]}}
        pods.append(p)

    client = FakeClusterClient(
        routes=[FLOW_HEALTHY_ROUTE],
        services=[FLOW_HEALTHY_SERVICE],
        endpoints=[FLOW_HEALTHY_ENDPOINTS],
        pods=pods,
        pod_metrics=pod_metrics,
        events=[],
    )
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)

    report = AppFlowScanner(client).run()
    healthy = next(a for a in report.apps if a.app == "flow-healthy")
    assert healthy.enrichment is not None
    assert healthy.enrichment.app_metrics is not None
    assert healthy.enrichment.app_metrics.metrics_state == "ok"
    assert healthy.enrichment.pods[0].containers[0].cpu_pct is not None
