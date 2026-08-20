"""Phase E1 — compact table + investigation drawer frontend markers (TC-E1-*)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def _html() -> str:
    return TestClient(app).get("/legacy").text


def test_view_switcher_and_compact_table_markers():  # TC-E1-01
    html = _html()
    assert 'id="appViewSwitcher"' in html
    assert 'data-view="cards"' in html
    assert 'data-view="compact"' in html
    assert 'id="appCompactTable"' in html
    assert 'id="investigationDrawer"' in html
    assert "renderCompactTable" in html
    assert "openInvestigationDrawer" in html


def test_compact_uses_summary_and_detail_api():  # TC-E1-02
    html = _html()
    assert "view=summary" in html
    assert "/api/apps/flows/app" in html
    assert 'localStorage.setItem("ocpAppListView"' in html or "ocpAppListView" in html


def test_compact_row_has_no_enrichment_dom():  # TC-E1-03
    html = _html()
    # Compact rows are built as simple <tr> cells — no card-enrichment in row template.
    start = html.find("function renderCompactTable")
    assert start > 0
    end = html.find("function renderAppFlows", start)
    chunk = html[start:end]
    assert "card-enrichment" not in chunk
    assert "renderAppEnrichmentBody" not in chunk
    assert "compact-investigate-btn" in chunk
