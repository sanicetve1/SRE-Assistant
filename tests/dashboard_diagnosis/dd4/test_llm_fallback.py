"""Phase DD4 — LLM fallback for inconclusive apps (TC-DD4-*).

LLM is always mocked. Fallback runs only in the background scan.
"""

from __future__ import annotations

import pytest

from app.diagnostic.llm_fallback import apply_llm_fallback


class _FakeMsg:
    def __init__(self, content):
        self.content = content


class _FakeLLM:
    def __init__(self, text="Likely image pull issue. oc get pods -n ns"):
        self.text = text
        self.calls = 0

    def invoke(self, _messages):
        self.calls += 1
        return _FakeMsg(self.text)


class _BoomLLM:
    def __init__(self):
        self.calls = 0

    def invoke(self, _messages):
        self.calls += 1
        raise RuntimeError("llm down")


def _report(*apps):
    return {"apps": list(apps)}


def _app(name, status):
    return {
        "app": name,
        "namespace": "ns",
        "hops": [{"id": "pods", "status": "fail", "detail": "unknown"}],
        "diagnosis": {"root_cause": None, "status": status, "evidence": []},
    }


def test_flag_off_no_llm_calls(monkeypatch):  # TC-DD4-01
    monkeypatch.setattr("app.config.DASHBOARD_LLM_FALLBACK", False)
    llm = _FakeLLM()
    report = _report(_app("a", "inconclusive"))
    apply_llm_fallback(report, llm_factory=lambda: llm)
    assert llm.calls == 0


def test_complete_app_not_eligible(monkeypatch):  # TC-DD4-02
    monkeypatch.setattr("app.config.DASHBOARD_LLM_FALLBACK", True)
    llm = _FakeLLM()
    report = _report(_app("a", "complete"))
    apply_llm_fallback(report, llm_factory=lambda: llm)
    assert llm.calls == 0
    assert "llm_derived" not in report["apps"][0]["diagnosis"]


def test_inconclusive_app_gets_narrative(monkeypatch):  # TC-DD4-03
    monkeypatch.setattr("app.config.DASHBOARD_LLM_FALLBACK", True)
    llm = _FakeLLM("Root cause: config missing")
    report = _report(_app("a", "inconclusive"))
    apply_llm_fallback(report, llm_factory=lambda: llm)
    diag = report["apps"][0]["diagnosis"]
    assert llm.calls == 1
    assert diag["llm_derived"] is True
    assert "config missing" in diag["llm_summary"]


def test_cap_limits_calls(monkeypatch):  # TC-DD4-04
    monkeypatch.setattr("app.config.DASHBOARD_LLM_FALLBACK", True)
    monkeypatch.setattr("app.config.DASHBOARD_LLM_FALLBACK_MAX_APPS", 2)
    llm = _FakeLLM()
    report = _report(
        _app("a", "inconclusive"),
        _app("b", "inconclusive"),
        _app("c", "inconclusive"),
    )
    apply_llm_fallback(report, llm_factory=lambda: llm)
    assert llm.calls == 2


def test_llm_failure_degrades_gracefully(monkeypatch):  # TC-DD4-05
    monkeypatch.setattr("app.config.DASHBOARD_LLM_FALLBACK", True)
    llm = _BoomLLM()
    report = _report(_app("a", "inconclusive"))
    apply_llm_fallback(report, llm_factory=lambda: llm)
    diag = report["apps"][0]["diagnosis"]
    assert diag["status"] == "inconclusive"
    assert "llm_derived" not in diag


def test_result_flagged_llm_derived(monkeypatch):  # TC-DD4-06
    monkeypatch.setattr("app.config.DASHBOARD_LLM_FALLBACK", True)
    llm = _FakeLLM()
    report = _report(_app("a", "inconclusive"))
    apply_llm_fallback(report, llm_factory=lambda: llm)
    assert report["apps"][0]["diagnosis"].get("llm_derived") is True


def test_ui_has_llm_badge_hook():  # TC-DD4-02 (frontend badge)
    from fastapi.testclient import TestClient

    from app.web.server import app

    html = TestClient(app).get("/legacy").text
    assert "diag-llm-badge" in html
    assert "llm_derived" in html
