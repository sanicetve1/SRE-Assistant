"""React UI serving — / serves SPA; /legacy keeps monolithic HTML."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.web.server import app

UI_INDEX = Path("app/web/static/ui/index.html")


def test_legacy_route_serves_monolithic_html():
    html = TestClient(app).get("/legacy").text
    assert "navDashboard" in html or "dashboardView" in html


def test_root_serves_react_when_built():
    if not UI_INDEX.is_file():
        return
    res = TestClient(app).get("/")
    assert res.status_code == 200
    body = res.text
    assert "/ui/assets/" in body or "SRE Agent" in body


def test_rca_spa_fallback_when_built():
    if not UI_INDEX.is_file():
        return
    res = TestClient(app).get("/rca")
    assert res.status_code == 200
    assert "/ui/assets/" in res.text or "SRE Agent" in res.text


def test_rca_run_requires_incident_or_window():
    res = TestClient(app).post("/api/rca/run", json={"app": "sre-agent", "namespace": "sre-uat"})
    assert res.status_code == 422
