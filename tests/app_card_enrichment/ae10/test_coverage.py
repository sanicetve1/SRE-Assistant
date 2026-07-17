"""Phase AE10 — PVC storage detail + coverage (TC-AE10-*)."""

from __future__ import annotations

from app.scanner.enrichment.coverage import build_coverage
from app.scanner.enrichment.resources import _pvc_detail


def test_pvc_detail_storage_class():  # TC-AE10-01
    pvc = {
        "status": {"phase": "Bound"},
        "spec": {
            "storageClassName": "gp3-csi",
            "resources": {"requests": {"storage": "5Gi"}},
        },
    }
    detail = _pvc_detail(pvc)
    assert "Bound" in detail
    assert "gp3-csi" in detail
    assert "5Gi" in detail


def test_coverage_lists():  # TC-AE10-02
    cov = build_coverage(has_route=True, has_pods=True)
    assert any("NetworkPolicy" in x for x in cov.checked)
    assert any("Route TLS" in x for x in cov.checked)
    assert cov.not_checked


def test_coverage_no_pods():  # TC-AE10-03
    cov = build_coverage(has_route=False, has_pods=False)
    assert any("no pods" in x.lower() for x in cov.not_checked)


def test_scanner_coverage_present(monkeypatch):  # TC-AE10-04
    from app.scanner.app_flows import AppFlowScanner
    from tests.phase12.fake_cluster import NS, FakeClusterClient

    route = {
        "metadata": {"name": "web", "namespace": NS},
        "spec": {"host": "web.example.com", "to": {"kind": "Service", "name": "web"}},
        "status": {"ingress": [{"conditions": [{"type": "Admitted", "status": "True"}]}]},
    }
    service = {"metadata": {"name": "web", "namespace": NS}, "spec": {"selector": {"app": "web"}, "ports": [{"port": 8080}]}}
    client = FakeClusterClient(
        routes=[route],
        services=[service],
        endpoints=[{"metadata": {"name": "web", "namespace": NS}, "subsets": [{"addresses": [{"ip": "1.1.1.1"}]}]}],
        pods=[],
        events=[],
    )
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)

    report = AppFlowScanner(client).run()
    web = next(a for a in report.apps if a.app == "web")
    assert web.enrichment.coverage is not None
    assert web.enrichment.coverage.checked
