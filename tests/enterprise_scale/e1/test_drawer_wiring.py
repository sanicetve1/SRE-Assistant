"""UI wiring markers for compact investigation drawer (E1 fix)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.web.server import app


def _html() -> str:
    return TestClient(app).get("/legacy").text


def test_shared_interactive_wiring_helpers():
    html = _html()
    assert "function wireAppInteractiveRoot" in html
    assert "function paintInvestigationDrawer" in html
    assert "function scheduleDrawerPoll" in html
    assert "function stopDrawerPoll" in html


def test_drawer_wires_details_tabs_and_hop_path():
    html = _html()
    # Shared binder must handle both controls used inside the drawer.
    start = html.find("function wireAppInteractiveRoot")
    end = html.find("function paintInvestigationDrawer", start)
    chunk = html[start:end]
    assert ".details-tab" in chunk
    assert ".hop-path-toggle" in chunk
    assert ".details-drawer-head" in chunk
    assert ".actions-toggle" in chunk
    assert "onRerender" in chunk


def test_drawer_agentic_poll_and_rerender():
    html = _html()
    assert "scheduleDrawerPoll()" in html
    assert "openInvestigationDrawer(ctx.appName, ctx.namespace" in html
    assert "paintInvestigationDrawer(app)" in html
    assert "#appGrid .app-agentic-btn" in html
    assert "#appGrid .app-investigate-btn" in html

def test_view_switch_clears_stale_layout():
    html = _html()
    assert 'appGrid").innerHTML = ""' in html or "appGrid\").innerHTML = \"\"" in html
    assert "setAppListLayout(appListView)" in html
