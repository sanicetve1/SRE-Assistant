"""Phase DD2 — card report rendering (TC-DD2-*).

Frontend is primarily validated via the UI checkpoint + served-HTML markers.
Skeleton stubs kept for the marker/import checks added when DD2 lands.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def test_served_html_contains_render_hooks():  # TC-DD2-08
    html = TestClient(app).get("/").text
    for marker in (
        "renderCardDiagnosis",
        "card-diagnosis",
        "diag-plan",
        "Remediation plan",
    ):
        assert marker in html, f"missing render hook: {marker}"
