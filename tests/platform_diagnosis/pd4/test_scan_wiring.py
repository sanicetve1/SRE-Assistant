"""PD4 — scanner wiring for platform snapshot at scan time."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from app.scanner import app_flows


@pytest.fixture(autouse=True)
def enable_flags(monkeypatch):
    # setattr (not reload): reload re-reads .env and can re-enable the reasoner.
    monkeypatch.setenv("DASHBOARD_DIAGNOSIS", "true")
    monkeypatch.setenv("DIAGNOSTIC_PLATFORM_CAUSES", "true")
    monkeypatch.setattr("app.config.DASHBOARD_DIAGNOSIS", True)
    monkeypatch.setattr("app.config.DIAGNOSTIC_PLATFORM_CAUSES", True)
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")


def test_scan_diagnosis_includes_platform(monkeypatch):
    monkeypatch.setattr(app_flows.app_config, "DASHBOARD_DIAGNOSIS", True)
    monkeypatch.setattr(app_flows.app_config, "DIAGNOSTIC_PLATFORM_CAUSES", True)

    captured: dict = {}

    def fake_build_platform_snapshot(**kwargs):
        captured.update(kwargs)
        from app.diagnostic.types import PlatformSnapshot

        return PlatformSnapshot(quota_exceeded=True)

    with patch(
        "app.diagnostic.platform_snapshot.build_platform_snapshot",
        side_effect=fake_build_platform_snapshot,
    ):
        result = app_flows._scan_diagnosis(
            namespace="ns",
            app_name="api",
            hops=[
                {"id": "endpoints", "status": "fail", "detail": "0 ready backends"},
                {"id": "pods", "status": "fail", "detail": "Pods Pending"},
            ],
            matched_pods=[
                {
                    "metadata": {"name": "api-1"},
                    "status": {
                        "phase": "Pending",
                        "conditions": [{"type": "Ready", "status": "False"}],
                    },
                }
            ],
            app_events=[{"message": "exceeded quota: team-quota", "reason": "FailedCreate"}],
            workload_kind="Deployment",
            workload={"spec": {"replicas": 1}, "status": {"readyReplicas": 0}},
            overall_status="fail",
            route={"metadata": {"name": "api"}, "spec": {}},
            enrich_ctx=object(),
        )

    assert captured.get("app_name") == "api"
    assert result is not None
    assert result.get("root_cause") == "resource_quota_exceeded"


def test_scan_diagnosis_none_when_dashboard_diagnosis_off(monkeypatch):
    monkeypatch.setattr(app_flows.app_config, "DASHBOARD_DIAGNOSIS", False)
    assert (
        app_flows._scan_diagnosis(
            namespace="ns",
            app_name="api",
            hops=[],
            matched_pods=[],
            app_events=[],
            workload_kind=None,
            workload=None,
            overall_status="fail",
        )
        is None
    )
