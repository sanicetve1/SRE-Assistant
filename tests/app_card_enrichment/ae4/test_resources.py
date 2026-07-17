"""Phase AE4 — resource inventory (TC-AE4-*)."""

from __future__ import annotations

from app.scanner.enrichment.context import EnrichmentContext
from app.scanner.enrichment.references import referenced_names
from app.scanner.enrichment.resources import build_resource_groups


def _pod(spec: dict) -> dict:
    return {"metadata": {"name": "p1"}, "spec": spec, "status": {"phase": "Running"}}


def test_refs_volumes():  # TC-AE4-01
    pod = _pod(
        {
            "volumes": [
                {"name": "c", "configMap": {"name": "cm-a"}},
                {"name": "s", "secret": {"secretName": "sec-a"}},
            ]
        }
    )
    refs = referenced_names([pod])
    assert "cm-a" in refs["configmaps"]
    assert "sec-a" in refs["secrets"]


def test_refs_envfrom_snake():  # TC-AE4-02
    pod = _pod(
        {
            "containers": [
                {
                    "name": "app",
                    "env_from": [
                        {"config_map_ref": {"name": "cm-env"}},
                        {"secret_ref": {"name": "sec-env"}},
                    ],
                }
            ]
        }
    )
    refs = referenced_names([pod])
    assert "cm-env" in refs["configmaps"]
    assert "sec-env" in refs["secrets"]


def test_refs_valuefrom():  # TC-AE4-03
    pod = _pod(
        {
            "containers": [
                {
                    "name": "app",
                    "env": [
                        {"name": "A", "valueFrom": {"configMapKeyRef": {"name": "cm-k"}}},
                        {"name": "B", "valueFrom": {"secretKeyRef": {"name": "sec-k"}}},
                    ],
                }
            ]
        }
    )
    refs = referenced_names([pod])
    assert "cm-k" in refs["configmaps"]
    assert "sec-k" in refs["secrets"]


def test_refs_image_pull_secrets():  # TC-AE4-04
    pod = _pod({"imagePullSecrets": [{"name": "pull-sec"}], "containers": []})
    refs = referenced_names([pod])
    assert "pull-sec" in refs["secrets"]


def test_refs_pvc():  # TC-AE4-05
    pod = _pod(
        {"volumes": [{"name": "d", "persistentVolumeClaim": {"claimName": "data-pvc"}}]}
    )
    refs = referenced_names([pod])
    assert "data-pvc" in refs["pvcs"]


def _ctx_with_reads(reads: dict) -> EnrichmentContext:
    ctx = EnrichmentContext(namespace="ns")
    ctx.reads = reads
    return ctx


def test_configmap_group_ok():  # TC-AE4-06
    pod = _pod({"volumes": [{"name": "c", "configMap": {"name": "cm-a"}}]})
    reads = {
        "ConfigMap": ("ok", [{"metadata": {"name": "cm-a"}, "data": {"k1": "v", "k2": "v"}}], None),
        "Secret": ("ok", [], None),
        "PVC": ("ok", [], None),
        "HPA": ("ok", [], None),
    }
    groups = build_resource_groups(
        matched_pods=[pod], workload_kind="Deployment", app_name="x", ctx=_ctx_with_reads(reads)
    )
    cm = next(g for g in groups if g.kind == "ConfigMap")
    assert cm.state == "ok"
    assert cm.items[0].name == "cm-a"
    assert cm.items[0].detail == "2 keys"


def test_secret_group_not_used():  # TC-AE4-07
    pod = _pod({"containers": []})
    reads = {
        "ConfigMap": ("ok", [], None),
        "Secret": ("ok", [{"metadata": {"name": "unused"}}], None),
        "PVC": ("ok", [], None),
        "HPA": ("ok", [], None),
    }
    groups = build_resource_groups(
        matched_pods=[pod], workload_kind=None, app_name="x", ctx=_ctx_with_reads(reads)
    )
    sec = next(g for g in groups if g.kind == "Secret")
    assert sec.state == "not_used"
    assert sec.items == []


def test_pvc_detail():  # TC-AE4-08
    pod = _pod({"volumes": [{"name": "d", "persistentVolumeClaim": {"claimName": "data"}}]})
    reads = {
        "ConfigMap": ("ok", [], None),
        "Secret": ("ok", [], None),
        "PVC": (
            "ok",
            [
                {
                    "metadata": {"name": "data"},
                    "status": {"phase": "Bound"},
                    "spec": {"resources": {"requests": {"storage": "5Gi"}}},
                }
            ],
            None,
        ),
        "HPA": ("ok", [], None),
    }
    groups = build_resource_groups(
        matched_pods=[pod], workload_kind=None, app_name="x", ctx=_ctx_with_reads(reads)
    )
    pvc = next(g for g in groups if g.kind == "PVC")
    assert pvc.state == "ok"
    assert pvc.items[0].detail == "Bound · 5Gi"


def test_group_denied():  # TC-AE4-09
    reads = {
        "ConfigMap": ("ok", [], None),
        "Secret": ("rbac_denied", None, "forbidden"),
        "PVC": ("ok", [], None),
        "HPA": ("ok", [], None),
    }
    groups = build_resource_groups(
        matched_pods=[], workload_kind=None, app_name="x", ctx=_ctx_with_reads(reads)
    )
    sec = next(g for g in groups if g.kind == "Secret")
    assert sec.state == "rbac_denied"
    assert sec.note == "forbidden"


def test_group_missing_method():  # TC-AE4-10
    reads = {"ConfigMap": ("ok", [], None), "Secret": ("ok", [], None), "PVC": ("ok", [], None)}
    # HPA key absent → read is None → unavailable
    groups = build_resource_groups(
        matched_pods=[], workload_kind=None, app_name="x", ctx=_ctx_with_reads(reads)
    )
    hpa = next(g for g in groups if g.kind == "HPA")
    assert hpa.state == "unavailable"


def test_hpa_targets_workload():  # TC-AE4-11
    reads = {
        "ConfigMap": ("ok", [], None),
        "Secret": ("ok", [], None),
        "PVC": ("ok", [], None),
        "HPA": (
            "ok",
            [
                {
                    "metadata": {"name": "web-hpa"},
                    "spec": {
                        "scaleTargetRef": {"kind": "Deployment", "name": "web"},
                        "minReplicas": 2,
                        "maxReplicas": 5,
                    },
                }
            ],
            None,
        ),
    }
    groups = build_resource_groups(
        matched_pods=[], workload_kind="Deployment", app_name="web", ctx=_ctx_with_reads(reads)
    )
    hpa = next(g for g in groups if g.kind == "HPA")
    assert hpa.state == "ok"
    assert hpa.items[0].detail == "2→5"


def test_hpa_not_targeting():  # TC-AE4-12
    reads = {
        "ConfigMap": ("ok", [], None),
        "Secret": ("ok", [], None),
        "PVC": ("ok", [], None),
        "HPA": (
            "ok",
            [{"metadata": {"name": "other"}, "spec": {"scaleTargetRef": {"kind": "Deployment", "name": "other"}}}],
            None,
        ),
    }
    groups = build_resource_groups(
        matched_pods=[], workload_kind="Deployment", app_name="web", ctx=_ctx_with_reads(reads)
    )
    hpa = next(g for g in groups if g.kind == "HPA")
    assert hpa.state == "not_used"


def test_scanner_flag_on_resources(monkeypatch):  # TC-AE4-13
    from app.scanner.app_flows import AppFlowScanner
    from tests.phase12.fake_cluster import NS, FakeClusterClient

    route = {
        "metadata": {"name": "web", "namespace": NS},
        "spec": {"host": "web.example.com", "to": {"kind": "Service", "name": "web"}},
        "status": {"ingress": [{"conditions": [{"type": "Admitted", "status": "True"}]}]},
    }
    service = {
        "metadata": {"name": "web", "namespace": NS},
        "spec": {"selector": {"app": "web"}, "ports": [{"port": 8080}]},
    }
    pod = {
        "metadata": {"name": "web-1", "namespace": NS, "labels": {"app": "web"}},
        "spec": {
            "node_name": "n1",
            "containers": [
                {
                    "name": "app",
                    "resources": {"limits": {"cpu": "500m", "memory": "256Mi"}},
                    "env_from": [{"config_map_ref": {"name": "web-config"}}],
                }
            ],
            "volumes": [{"name": "d", "persistentVolumeClaim": {"claimName": "web-data"}}],
        },
        "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]},
    }
    client = FakeClusterClient(
        routes=[route],
        services=[service],
        endpoints=[{"metadata": {"name": "web", "namespace": NS}, "subsets": [{"addresses": [{"ip": "1.1.1.1"}]}]}],
        pods=[pod],
        events=[],
        config_maps=[{"metadata": {"name": "web-config", "namespace": NS}, "data": {"a": "b"}}],
        pvcs=[{"metadata": {"name": "web-data", "namespace": NS}, "status": {"phase": "Bound"}, "spec": {"resources": {"requests": {"storage": "1Gi"}}}}],
        hpas=[],
    )
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)

    report = AppFlowScanner(client).run()
    web = next(a for a in report.apps if a.app == "web")
    assert web.enrichment is not None
    kinds = {g.kind: g for g in web.enrichment.resources}
    assert kinds["ConfigMap"].state == "ok"
    assert kinds["ConfigMap"].items[0].name == "web-config"
    assert kinds["PVC"].items[0].name == "web-data"
    assert kinds["Secret"].state == "not_used"
