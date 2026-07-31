"""AE11 — deterministic startup triage on failed apps."""

from __future__ import annotations

from app.scanner.app_flows import AppFlowScanner
from tests.phase12.fake_cluster import (
    FLOW_BROKEN_EVENT,
    FLOW_BROKEN_PODS,
    FLOW_BROKEN_ROUTE,
    FLOW_BROKEN_SERVICE,
    FLOW_HEALTHY_ENDPOINTS,
    FLOW_HEALTHY_PODS,
    FLOW_HEALTHY_ROUTE,
    FLOW_HEALTHY_SERVICE,
    NS,
    FakeClusterClient,
)


def test_startup_triage_collects_pod_event_and_log_signals(monkeypatch):
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)
    monkeypatch.setattr("app.config.DASHBOARD_STARTUP_TRIAGE", True)
    monkeypatch.setattr("app.config.DASHBOARD_LOG_TAIL_LINES", 50)

    report = AppFlowScanner(
        FakeClusterClient(
            routes=[FLOW_BROKEN_ROUTE],
            services=[FLOW_BROKEN_SERVICE],
            endpoints=[
                {"metadata": {"name": "flow-broken", "namespace": NS}, "subsets": []},
            ],
            pods=FLOW_BROKEN_PODS,
            events=[FLOW_BROKEN_EVENT],
            pod_logs={
                "flow-broken-1": "FATAL: could not connect to database: connection refused",
                "flow-broken-2": "CreateContainerConfigError: missing key DATABASE_URL",
            },
        )
    ).run(namespace_filter=NS)

    app = next(a for a in report.apps if a.app == "flow-broken")
    triage = app.enrichment.startup_triage
    assert triage is not None
    assert triage.findings
    codes = {f.code for f in triage.findings}
    assert "config_error" in codes or "config_missing" in codes
    assert "db_conn" in codes
    assert triage.log_snippets


def test_startup_triage_not_rendered_for_healthy(monkeypatch):
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)
    monkeypatch.setattr("app.config.DASHBOARD_STARTUP_TRIAGE", True)
    report = AppFlowScanner(
        FakeClusterClient(
            routes=[FLOW_HEALTHY_ROUTE],
            services=[FLOW_HEALTHY_SERVICE],
            endpoints=[FLOW_HEALTHY_ENDPOINTS],
            pods=FLOW_HEALTHY_PODS,
            events=[],
        )
    ).run(namespace_filter=NS)
    app = next(a for a in report.apps if a.app == "flow-healthy")
    if app.overall_status in {"fail", "warn"}:
        # When HTTP route probe is enabled and the test host is unreachable,
        # overall status may degrade even for healthy pod/service wiring.
        assert app.enrichment.startup_triage is not None
        assert app.enrichment.startup_triage.findings == []
    else:
        assert app.enrichment.startup_triage is None


def test_startup_triage_log_rbac_note(monkeypatch):
    monkeypatch.setattr("app.config.APP_CARD_ENRICHMENT", True)
    monkeypatch.setattr("app.config.DASHBOARD_STARTUP_TRIAGE", True)
    report = AppFlowScanner(
        FakeClusterClient(
            routes=[FLOW_BROKEN_ROUTE],
            services=[FLOW_BROKEN_SERVICE],
            endpoints=[],
            pods=FLOW_BROKEN_PODS,
            events=[FLOW_BROKEN_EVENT],
            deny_pod_logs=True,
        )
    ).run(namespace_filter=NS)
    app = next(a for a in report.apps if a.app == "flow-broken")
    triage = app.enrichment.startup_triage
    assert triage is not None
    assert "Access denied" in (triage.note or "") or "forbidden" in (triage.note or "").lower()
