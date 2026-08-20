"""Shared fixtures: temporary SQLite DB per test."""

import pytest

from app.agent.session_store import SqliteSessionStore


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Tests must never hit a real LLM, even if a key is set in .env."""
    monkeypatch.setattr("app.config.OPENAI_API_KEY", "")


@pytest.fixture(autouse=True)
def math_test_defaults(monkeypatch):
    """Phases 1-6 always use mock-math unless a test overrides these."""
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["mock-math"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "math")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", [])


@pytest.fixture(autouse=True)
def diagnostic_reasoning_off_by_default(monkeypatch):
    """Keep legacy diagnose() path unless a test opts into the reasoner."""
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")


@pytest.fixture(autouse=True)
def rca_isolated(monkeypatch, tmp_path):
    """RCA detect/ELK must not use the developer's DB or a live ES during tests."""
    monkeypatch.setattr("app.config.RCA_DETECT_ENABLED", False)
    monkeypatch.setattr("app.config.RCA_DB_PATH", str(tmp_path / "rca-test.db"))
    monkeypatch.setattr("app.config.ELK_URL", "")


@pytest.fixture(autouse=True)
def agentic_diag_offline_by_default(monkeypatch):
    """Do not run live MCP / remediation playbooks unless a test opts in.

    Local ``.env`` often enables these for UAT; that short-circuits simulated
    agentic accounting and can leak real cluster calls during unit tests.
    """
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_REMEDIATION_PLAN", False)
    monkeypatch.setattr("app.config.DASHBOARD_AGENTIC_LIVE_MCP_READS", False)


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "test-checkpoints.db")


@pytest.fixture
def store(db_path):
    return SqliteSessionStore(db_path=db_path)
