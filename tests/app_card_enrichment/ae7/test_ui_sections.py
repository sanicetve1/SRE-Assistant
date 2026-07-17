"""Phase AE7 — collapsible App vs Platform UI (TC-AE7-*)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def test_served_html_collapse_hooks():  # TC-AE7-01/02
    html = TestClient(app).get("/").text
    for marker in (
        "renderEnrCollapse",
        "enr-collapse",
        "App metrics",
        "Platform context",
        "ENR_APP_KINDS",
        "ENR_PLATFORM_KINDS",
        "splitEnrResources",
    ):
        assert marker in html, f"missing: {marker}"


def test_collapse_toggle_handler():  # TC-AE7-03
    html = TestClient(app).get("/").text
    assert 'data-enr-toggle' in html
    assert "enr-collapse-head" in html
    assert "collapsedEnrSections" in html
