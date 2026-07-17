"""Phase AE8 — NetworkPolicy + PDB (TC-AE8-*)."""

from __future__ import annotations

from app.scanner.enrichment.context import EnrichmentContext
from app.scanner.enrichment.platform_resources import (
    build_network_policy_group,
    build_pdb_group,
)


def _pod(labels=None):
    return {
        "metadata": {"name": "p1", "labels": labels or {"app": "web"}},
        "spec": {},
        "status": {},
    }


def test_network_policy_matches_pod():  # TC-AE8-01
    read = (
        "ok",
        [
            {
                "metadata": {"name": "deny-all"},
                "spec": {
                    "podSelector": {"matchLabels": {"app": "web"}},
                    "policyTypes": ["Ingress"],
                    "ingress": [],
                },
            }
        ],
        None,
    )
    grp = build_network_policy_group(read, [_pod()])
    assert grp.state == "ok"
    assert grp.items[0].name == "deny-all"
    assert "ingress" in (grp.items[0].detail or "")


def test_network_policy_not_used():  # TC-AE8-02
    read = ("ok", [{"metadata": {"name": "other"}, "spec": {"podSelector": {"matchLabels": {"app": "other"}}}}], None)
    grp = build_network_policy_group(read, [_pod()])
    assert grp.state == "not_used"


def test_pdb_scale_target():  # TC-AE8-03
    read = (
        "ok",
        [
            {
                "metadata": {"name": "web-pdb"},
                "spec": {
                    "minAvailable": 1,
                    "selector": {"matchLabels": {"app": "web"}},
                },
            }
        ],
        None,
    )
    grp = build_pdb_group(read, [_pod()], "Deployment", "web")
    assert grp.state == "ok"
    assert grp.items[0].name == "web-pdb"


def test_scanner_includes_netpol_pdb(monkeypatch):  # TC-AE8-04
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
    client = FakeClusterClient(
        routes=[route],
        services=[service],
        endpoints=[{"metadata": {"name": "web", "namespace": NS}, "subsets": [{"addresses": [{"ip": "1.1.1.1"}]}]}],
        pods=[pod],
        events=[],
        network_policies=[
            {"metadata": {"name": "np", "namespace": NS}, "spec": {"podSelector": {"matchLabels": {"app": "web"}}, "ingress": [{}]}}
        ],
        pdbs=[
            {"metadata": {"name": "pdb", "namespace": NS}, "spec": {"selector": {"matchLabels": {"app": "web"}}, "minAvailable": 1}}
        ],
    )
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [NS])
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)

    report = AppFlowScanner(client).run()
    web = next(a for a in report.apps if a.app == "web")
    kinds = {g.kind: g for g in web.enrichment.resources}
    assert kinds["NetworkPolicy"].state == "ok"
    assert kinds["PDB"].state == "ok"
