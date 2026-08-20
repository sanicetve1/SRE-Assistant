"""Phase DD2 — SRE card verdict/actions rendering (TC-DD2-*)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def test_served_html_contains_render_hooks():  # TC-DD2-08
    html = TestClient(app).get("/legacy").text
    for marker in (
        "renderVerdictStrip",
        "renderActionsStrip",
        "renderHopSummary",
        "buildWhyBullets",
        "card-section-label",
        "Do next",
        "Verdict",
    ):
        assert marker in html, f"missing render hook: {marker}"
