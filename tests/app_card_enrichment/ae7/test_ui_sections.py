"""Phase AE7 / SRE card — Details drawer + section layout (TC-AE7-*)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def test_served_html_details_drawer_hooks():  # TC-AE7-01/02
    html = TestClient(app).get("/legacy").text
    for marker in (
        "renderDetailsDrawer",
        "details-drawer",
        "details-tab",
        "Runtime",
        "Environment",
        "Events",
        "ENR_PLATFORM_KINDS",
        "splitEnrResources",
        "filterPlatformForApp",
    ):
        assert marker in html, f"missing: {marker}"


def test_details_toggle_handler():  # TC-AE7-03
    html = TestClient(app).get("/legacy").text
    assert "data-details-toggle" in html
    assert "details-drawer-head" in html
    assert "expandedDetailsDrawers" in html
