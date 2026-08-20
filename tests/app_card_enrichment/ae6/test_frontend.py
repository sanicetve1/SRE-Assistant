"""Phase AE6 — frontend render hooks (TC-AE6-*)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def test_served_html_render_hooks():  # TC-AE6-01/02
    html = TestClient(app).get("/legacy").text
    for marker in (
        "renderAppEnrichmentBody",
        "renderPlatformEnrichmentBody",
        "renderAppQuotaShare",
        "cap-fill",
        "enr-chip",
        "Access denied (RBAC)",
        "Metrics unavailable",
        "Workload platform",
        "share of project quota",
        "Traffic posture",
        "renderTrafficPosture",
        "renderStartupTriage",
        "renderAgenticDiag",
        "Run agent analysis",
        "agentic-approve-btn",
        "agentic-reject-btn",
        "Startup triage",
        "Coverage",
        "renderSreHero",
        "renderInvestigationDrawer",
        "What happened",
        "What next",
        "Investigation",
    ):
        assert marker in html, f"missing render hook: {marker}"
    assert "</span> ${escapeHtml(it.name)}" in html or '</span> ${escapeHtml(it.name)}' in html
    assert "ResourceQuotacompute" not in html
    assert "renderPlatformSignalRows" in html
    # SRE brief: Expect/Result live in remediation plan renderer, not failing-card hero.
    assert "renderSreHero(app, appKey)" in html
    assert "renderInvestigationDrawer(app, appKey)" in html
    assert "renderRemediationPlan" in html
    assert "remediation-step-expected" in html
    assert "Expect:" in html


def test_click_ignore_includes_details_drawer():  # TC-AE6-03
    html = TestClient(app).get("/legacy").text
    assert '.closest(".details-drawer")' in html


def test_sre_card_investigation_tabs():  # SRE hero UX
    html = TestClient(app).get("/legacy").text
    assert '["evidence", "Evidence"]' in html
    assert '["plan", "Plan"]' in html
    assert "Plan ready — open Investigation" in html
    assert "function renderSreHero" in html
    assert "remediation-step-result" in html
