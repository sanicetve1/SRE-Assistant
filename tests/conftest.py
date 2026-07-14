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


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "test-checkpoints.db")


@pytest.fixture
def store(db_path):
    return SqliteSessionStore(db_path=db_path)
