"""Phase AE6 — frontend render hooks (TC-AE6-*)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def test_served_html_render_hooks():  # TC-AE6-01/02
    html = TestClient(app).get("/").text
    for marker in (
        "renderCardEnrichment",
        "card-enrichment",
        "cap-fill",
        "enr-chip",
        "Access denied (RBAC)",
        "Metrics unavailable",
        "Platform context",
        "Coverage",
    ):
        assert marker in html, f"missing render hook: {marker}"


def test_click_ignore_includes_enrichment():  # TC-AE6-03
    html = TestClient(app).get("/").text
    assert '.closest(".card-enrichment")' in html
