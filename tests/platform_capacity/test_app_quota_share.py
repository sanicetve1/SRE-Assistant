"""App share of namespace deploy quota (compute-deploy)."""

from __future__ import annotations

from app.scanner.enrichment.platform_capacity import build_app_quota_share, _pick_deploy_quota
from fastapi.testclient import TestClient

from app.web.server import app


def _pod(cpu: str, mem: str) -> dict:
    return {
        "metadata": {"name": "p1"},
        "spec": {
            "containers": [
                {"name": "c", "resources": {"requests": {"cpu": cpu, "memory": mem}}}
            ]
        },
        "status": {"phase": "Running"},
    }


def test_pick_prefers_compute_deploy():
    quotas = [
        {"metadata": {"name": "compute-build"}, "status": {"hard": {"requests.cpu": "3"}}},
        {"metadata": {"name": "compute-deploy"}, "status": {"hard": {"requests.cpu": "10", "requests.memory": "100Gi"}}},
    ]
    picked = _pick_deploy_quota(quotas)
    assert picked is not None
    assert picked["metadata"]["name"] == "compute-deploy"


def test_app_quota_share_pct():
    quotas = [
        {
            "metadata": {"name": "compute-build"},
            "status": {"hard": {"requests.cpu": "3", "requests.memory": "14Gi"}, "used": {"requests.cpu": "0"}},
        },
        {
            "metadata": {"name": "compute-deploy"},
            "status": {
                "hard": {"requests.cpu": "10", "requests.memory": "100Gi"},
                "used": {"requests.cpu": "2"},
            },
        },
    ]
    share = build_app_quota_share([_pod("1", "10Gi")], ("ok", quotas, None))
    assert share is not None
    assert share.state == "ok"
    assert share.quota_name == "compute-deploy"
    assert share.cpu_request == "1"
    assert share.cpu_quota == "10"
    assert share.cpu_pct == 10.0
    assert share.mem_quota == "100Gi"
    assert share.mem_pct == 10.0


def test_app_quota_share_skips_build_only():
    quotas = [
        {"metadata": {"name": "compute-build"}, "status": {"hard": {"requests.cpu": "3"}}},
    ]
    share = build_app_quota_share([_pod("100m", "64Mi")], ("ok", quotas, None))
    assert share is not None
    assert share.state == "not_used"


def test_html_app_quota_share_markers():
    html = TestClient(app).get("/legacy").text
    assert "renderAppQuotaShare" in html
    assert "quota_share" in html
    assert "This app" in html and "share of project quota" in html
    assert "Full project quotas" in html
    # Must not dump ResourceQuota inventory on app card platform body
    assert "Shared across all apps in this namespace" not in html or "namespace panel" in html
