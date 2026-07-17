"""Phase AE9 — Route/TLS + SCC + ServiceAccount (TC-AE9-*)."""

from __future__ import annotations

from app.scanner.enrichment.platform_resources import (
    build_route_tls_group,
    build_scc_group,
    build_service_account_group,
)


def test_route_tls():  # TC-AE9-01
    route = {
        "metadata": {"name": "web"},
        "spec": {
            "host": "web.example.com",
            "tls": {"termination": "edge", "insecureEdgeTerminationPolicy": "Redirect"},
        },
    }
    grp = build_route_tls_group(route)
    assert grp.state == "ok"
    assert "TLS" in (grp.items[0].detail or "")


def test_route_not_used():  # TC-AE9-02
    assert build_route_tls_group(None).state == "not_used"


def test_scc_from_annotation():  # TC-AE9-03
    pod = {"metadata": {"annotations": {"openshift.io/scc": "restricted"}}, "spec": {}, "status": {}}
    grp = build_scc_group([pod])
    assert grp.state == "ok"
    assert grp.items[0].name == "restricted"


def test_scc_not_used():  # TC-AE9-04
    assert build_scc_group([{"metadata": {}, "spec": {}, "status": {}}]).state == "not_used"


def test_service_account_bindings():  # TC-AE9-05
    pod = {"metadata": {"name": "p"}, "spec": {"serviceAccountName": "my-sa"}, "status": {}}
    read = (
        "ok",
        [
            {
                "metadata": {"name": "rb1"},
                "subjects": [{"kind": "ServiceAccount", "name": "my-sa"}],
            }
        ],
        None,
    )
    grp = build_service_account_group(read, [pod])
    assert grp.state == "ok"
    assert grp.items[0].name == "my-sa"
    assert "RoleBinding" in (grp.items[0].detail or "")
