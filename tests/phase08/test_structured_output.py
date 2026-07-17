"""Phase 8 — structured OCP investigation reports."""

import pytest

from app.agent.nodes.format_answer import format_answer
from app.agent.prompts import OCP_SYSTEM_PROMPT, get_system_prompt
from app.agent.report_format import (
    has_report_structure,
    normalize_ocp_report,
    structure_iteration_fallback,
)
from app.agent.state import create_initial_state


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")


def test_ocp_prompt_requires_report_sections():
    assert "## Finding" in OCP_SYSTEM_PROMPT
    assert "## Evidence" in OCP_SYSTEM_PROMPT
    assert "## Operator actions" in OCP_SYSTEM_PROMPT
    assert "## Risk" in OCP_SYSTEM_PROMPT
    assert "YOU run every allowed read tool" in OCP_SYSTEM_PROMPT


def test_normalize_wraps_unstructured_tool_answer():
    raw = "Pod redis-abc is in CrashLoopBackOff in app-backend."
    out = normalize_ocp_report(raw, used_tools=True)
    assert has_report_structure(out)
    assert "CrashLoopBackOff" in out
    assert "## Risk" in out


def test_normalize_leaves_structured_answer():
    structured = (
        "## Finding\nAll pods running.\n\n"
        "## Evidence\n- pod-a Running\n\n"
        "## Assessment\nHealthy.\n\n"
        "## Operator actions\nNone\n\n"
        "## Risk\nread-only"
    )
    out = normalize_ocp_report(structured, used_tools=True)
    assert out == structured


def test_normalize_skips_greeting_without_tools():
    assert normalize_ocp_report("Hello!", used_tools=False) == "Hello!"


def test_iteration_fallback_is_structured():
    evidence = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": "pod-a Running"},
        {"tool": "ocp-mcp:events_list", "ok": False, "error": "denied"},
    ]
    text = structure_iteration_fallback(evidence)
    assert "## Finding" in text
    assert "ocp-mcp:pods_list" in text
    assert "denied" in text


async def test_format_answer_normalizes_ocp_investigation(ocp_env):
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "The quarkus pod is Running."
    state["evidence_this_turn"] = [
        {"tool": "ocp-mcp:pods_list", "ok": True, "output": "table", "error": None}
    ]
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert "## Finding" in state["final_answer"]
    assert state["status"] == "done"


async def test_format_answer_leaves_plain_greeting(ocp_env):
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "Hello! Ask me about your namespace."
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert state["final_answer"] == "Hello! Ask me about your namespace."


def test_get_system_prompt_ocp(ocp_env):
    assert get_system_prompt() == OCP_SYSTEM_PROMPT
