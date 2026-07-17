"""TC-94/TC-95: apply_playbook_suggestions merges into Phase 8 reports."""

import pytest

from app.agent.report_format import apply_playbook_suggestions, has_report_structure
from app.agent.state import Fact


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")


def _crashloop_facts() -> list[Fact]:
    return [
        Fact(
            subject="app-backend/redis-abc",
            subject_type="pod",
            key="symptom",
            value="CrashLoopBackOff",
            source="ocp-mcp:pods_list",
            turn=1,
        ),
        Fact(
            subject="app-backend/redis-abc",
            subject_type="pod",
            key="severity",
            value="high",
            source="ocp-mcp:pods_list",
            turn=1,
        ),
        Fact(
            subject="app-backend/redis-abc",
            subject_type="pod",
            key="phase",
            value="Running",
            source="ocp-mcp:pods_list",
            turn=1,
        ),
    ]


def test_merges_into_structured_report(ocp_env):
    report = (
        "## Finding\nPod redis-abc is crash-looping.\n\n"
        "## Evidence\n- redis-abc CrashLoopBackOff\n\n"
        "## Assessment\nContainer keeps restarting.\n\n"
        "## Operator actions\n"
        "1. Fix the crashing app.\n\n"
        "## Risk\nread-only"
    )
    out = apply_playbook_suggestions(report, _crashloop_facts())
    assert has_report_structure(out)
    assert "Playbook (crash_loop_backoff)" in out
    assert "oc delete pod" in out or "Fix the application" in out
    assert "Suggested tools" not in out


def test_appends_section_when_missing(ocp_env):
    report = "## Finding\nAll clear.\n\n## Risk\nread-only"
    out = apply_playbook_suggestions(report, _crashloop_facts())
    assert "## Operator actions" in out
    assert "Playbook (crash_loop_backoff)" in out


def test_idempotent_second_apply(ocp_env):
    report = "## Finding\nIssue.\n\n## Operator actions\n1. Wait.\n\n## Risk\nread-only"
    once = apply_playbook_suggestions(report, _crashloop_facts())
    twice = apply_playbook_suggestions(once, _crashloop_facts())
    assert twice.count("Playbook (crash_loop_backoff)") == 1


def test_math_profile_leaves_report_unchanged(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["mock-math"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "math")
    report = "## Finding\n8\n\n## Operator actions\n1. Done.\n\n## Risk\nnone"
    out = apply_playbook_suggestions(report, _crashloop_facts())
    assert out == report
