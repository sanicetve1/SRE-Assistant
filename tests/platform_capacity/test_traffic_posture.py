"""Traffic posture from NetworkPolicy structure (real OCP semantics)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.scanner.enrichment.traffic_posture import build_traffic_posture
from app.web.server import app


def _pod(labels: dict) -> dict:
    return {"metadata": {"name": "p1", "labels": labels}, "spec": {}, "status": {"phase": "Running"}}


def _np(name: str, *, pod_selector: dict | None, ingress=None, egress=None, policy_types=None):
    spec: dict = {"podSelector": pod_selector if pod_selector is not None else {}}
    if ingress is not None:
        spec["ingress"] = ingress
    if egress is not None:
        spec["egress"] = egress
    if policy_types is not None:
        spec["policyTypes"] = policy_types
    return {"metadata": {"name": name}, "spec": spec}


def test_namespace_wide_empty_selector_collapsed():
    """Empty podSelector = all pods — counted as namespace-wide, not app inventory."""
    pols = [
        _np(
            "allow-monitoring",
            pod_selector={},
            ingress=[{"from": [{"namespaceSelector": {"matchLabels": {"name": "openshift-monitoring"}}}]}],
            policy_types=["Ingress"],
        ),
        _np(
            "allow-same-ns",
            pod_selector={},
            ingress=[{"from": [{"podSelector": {}}]}],
            policy_types=["Ingress"],
        ),
    ]
    posture = build_traffic_posture(("ok", pols, None), [_pod({"app": "payments"})])
    assert posture is not None
    assert posture.state == "ok"
    assert posture.namespace_wide_count == 2
    assert posture.app_policies == []
    assert posture.ingress_mode == "restricted"
    assert "namespace-wide" in (posture.namespace_wide_summary or "")


def test_app_scoped_isolating_policy():
    pols = [
        _np(
            "payments-lockdown",
            pod_selector={"matchLabels": {"app": "payments"}},
            ingress=[],
            policy_types=["Ingress"],
        ),
    ]
    posture = build_traffic_posture(("ok", pols, None), [_pod({"app": "payments"})])
    assert posture.ingress_mode == "isolated"
    assert len(posture.app_policies) == 1
    assert posture.app_policies[0].name == "payments-lockdown"
    assert posture.app_policies[0].isolating_ingress is True
    assert posture.isolating is True
    assert posture.warning


def test_app_policy_does_not_match_other_app():
    pols = [
        _np(
            "other-app-np",
            pod_selector={"matchLabels": {"app": "other"}},
            ingress=[],
            policy_types=["Ingress"],
        ),
    ]
    posture = build_traffic_posture(("ok", pols, None), [_pod({"app": "payments"})])
    assert posture.namespace_wide_count == 0
    assert posture.app_policies == []
    assert posture.ingress_mode == "open"


def test_mixed_ns_wide_and_app_restricted():
    pols = [
        _np(
            "ns-allow-ingress-controller",
            pod_selector={},
            ingress=[{"from": [{"namespaceSelector": {"matchLabels": {"network.openshift.io/policy-group": "ingress"}}}]}],
            policy_types=["Ingress"],
        ),
        _np(
            "checkout-allow-frontend",
            pod_selector={"matchLabels": {"app": "checkout"}},
            ingress=[{"from": [{"podSelector": {"matchLabels": {"app": "frontend"}}}]}],
            policy_types=["Ingress"],
        ),
    ]
    posture = build_traffic_posture(("ok", pols, None), [_pod({"app": "checkout"})])
    assert posture.namespace_wide_count == 1
    assert len(posture.app_policies) == 1
    assert posture.app_policies[0].name == "checkout-allow-frontend"
    assert posture.ingress_mode == "restricted"
    assert "selected pods" in (posture.app_policies[0].rule_hint or "")


def test_egress_isolated():
    pols = [
        _np(
            "deny-egress",
            pod_selector={"matchLabels": {"app": "batch"}},
            egress=[],
            policy_types=["Egress"],
        ),
    ]
    posture = build_traffic_posture(("ok", pols, None), [_pod({"app": "batch"})])
    assert posture.egress_mode == "isolated"
    assert posture.ingress_mode == "open"


def test_html_traffic_posture_markers():
    html = TestClient(app).get("/legacy").text
    assert "renderTrafficPosture" in html
    assert "Traffic posture" in html
    assert "Namespace-wide" in html
    assert "App-scoped policies" in html
    assert "traffic_posture" in html
