"""Namespace panel UX — structured quota metrics and LimitRange defaults."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.scanner.enrichment.namespace_guards import build_limitrange_group, build_quota_group
from app.web.server import app


def test_quota_metrics_labels_and_pct():
    read = (
        "ok",
        [
            {
                "metadata": {"name": "compute-build"},
                "status": {
                    "hard": {
                        "requests.cpu": "3",
                        "requests.memory": "14Gi",
                        "limits.cpu": "20",
                        "requests.storage": "50Gi",
                    },
                    "used": {
                        "requests.cpu": "0",
                        "requests.memory": "0",
                        "limits.cpu": "0",
                        "requests.storage": "5Gi",
                    },
                },
            }
        ],
        None,
    )
    grp = build_quota_group(read)
    item = grp.items[0]
    assert item.name == "compute-build"
    by_key = {m.key: m for m in item.metrics}
    assert by_key["requests.cpu"].label == "CPU requests"
    assert by_key["requests.cpu"].pct == 0.0
    assert by_key["requests.memory"].label == "Memory requests"
    assert by_key["requests.memory"].hard == "14Gi"
    assert by_key["requests.storage"].label == "Storage requests"
    assert by_key["requests.storage"].pct == 10.0
    detail = item.detail or ""
    assert "CPU req" in detail
    assert "requests.cpu=" not in detail


def test_limitrange_structured_defaults():
    read = (
        "ok",
        [
            {
                "metadata": {"name": "resource-limits"},
                "spec": {
                    "limits": [
                        {
                            "type": "Container",
                            "defaultRequest": {"cpu": "10m", "memory": "64Mi"},
                            "default": {"cpu": "1", "memory": "1000Mi"},
                        }
                    ]
                },
            }
        ],
        None,
    )
    grp = build_limitrange_group(read)
    d = grp.items[0].limit_defaults[0]
    assert d.request_cpu == "10m"
    assert d.request_memory == "64Mi"
    assert d.limit_cpu == "1"
    assert d.limit_memory == "1000Mi"


def test_html_ns_panel_no_resourcequota_chip_concat():
    html = TestClient(app).get("/legacy").text
    assert "renderNamespaceQuotas" in html
    assert "renderNamespaceLimitRanges" in html
    assert "ns-quota-card" in html
    assert "Project quotas" in html
    # Dedicated renderers — must not wire ns panel through chip concat for quotas
    assert "renderNamespacePlatformGroup(\"Namespace quota" not in html
    assert "Can't read cluster node capacity" in html


def test_html_app_card_platform_uses_quota_cards():
    html = TestClient(app).get("/legacy").text
    assert "Workload platform" in html
    assert "renderAppQuotaShare" in html
    assert "share of project quota" in html
    assert "renderTrafficPosture" in html
    assert "Traffic posture" in html
    assert "</span> ${escapeHtml(it.name)}" in html
    assert 'renderResourceChips(platform' not in html
    assert "quota_share" in html
    assert "traffic_posture" in html
