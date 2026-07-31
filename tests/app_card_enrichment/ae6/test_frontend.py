"""Phase AE6 — frontend render hooks (TC-AE6-*)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def test_served_html_render_hooks():  # TC-AE6-01/02
    html = TestClient(app).get("/").text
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
        "Agentic deep diagnosis",
        "Run agent analysis",
        "agentic-approve-btn",
        "agentic-reject-btn",
        "Startup triage",
        "Coverage",
    ):
        assert marker in html, f"missing render hook: {marker}"
    assert "</span> ${escapeHtml(it.name)}" in html or '</span> ${escapeHtml(it.name)}' in html
    assert "ResourceQuotacompute" not in html
    assert "renderPlatformSignalRows" in html


def test_click_ignore_includes_details_drawer():  # TC-AE6-03
    html = TestClient(app).get("/").text
    assert '.closest(".details-drawer")' in html
