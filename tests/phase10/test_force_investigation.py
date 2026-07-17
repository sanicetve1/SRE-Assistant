"""Agent must keep running allowed read tools before answering."""

import pytest

from app.agent.graph import build_graph
from app.agent.investigation import maybe_force_tool_gathering
from app.agent.state import create_initial_state
from app.tools.policy import ToolPolicyEngine
from app.tools.policy_rules import OCP_RULES
from app.tools.providers.ocp_mcp import OCPMCPProvider
from app.tools.registry import ProviderRegistry
from tests.phase03.fake_llm import FakeLLM, answer, tool_call
from tests.phase07.fake_mcp import FakeMCPClient


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["app-backend"])
    monkeypatch.setattr("app.config.MAX_TOOL_ITERATIONS", 6)


def test_maybe_force_events_after_empty_pods(ocp_env):
    state = create_initial_state()
    state["current_question"] = (
        "Investigate ONLY app 'flow-broken' in namespace 'sanicetve1-dev'."
    )
    state["iteration_count"] = 1
    state["status"] = "answering"
    state["final_answer"] = "done too early"
    state["selected_tools"] = [
        {"qualified_name": "ocp-mcp:pods_list"},
        {"qualified_name": "ocp-mcp:events_list"},
        {"qualified_name": "ocp-mcp:resources_list"},
    ]
    state["evidence_this_turn"] = [
        {
            "tool": "ocp-mcp:pods_list",
            "args": {"namespace": "sanicetve1-dev"},
            "ok": True,
            "output": {
                "apiVersion": "v1",
                "kind": "List",
                "namespace": "sanicetve1-dev",
                "items": [],
                "summary": "No pods found",
            },
            "error": None,
        }
    ]
    assert maybe_force_tool_gathering(state) is True
    assert state["status"] == "gathering"
    assert state["pending_tool_calls"]
    assert "events_list" in state["pending_tool_calls"][0]["tool"]


async def test_graph_forces_second_tool_when_llm_answers_early(store, ocp_env):
    """LLM tries to answer after pods_list; graph forces more read tools."""
    fake = FakeMCPClient()
    llm = FakeLLM(
        [
            tool_call(
                "ocp-mcp__pods_list",
                {"namespace": "app-backend"},
                "call_1",
            ),
            # Premature answers — investigation layer forces pods_log / events / get
            answer("## Finding\nSomething failed.\n\n## Risk\nread-only"),
            answer("## Finding\nStill incomplete.\n\n## Risk\nread-only"),
            answer("## Finding\nStill incomplete.\n\n## Risk\nread-only"),
            answer(
                "## Finding\nredis-abc CrashLoopBackOff.\n\n"
                "## Evidence\n- pods_list, pods_log, events_list\n\n"
                "## Assessment\nCrash loop.\n\n"
                "## Operator actions\nNone\n\n"
                "## Risk\nread-only"
            ),
        ]
    )

    graph = build_graph(
        store,
        registry=ProviderRegistry([OCPMCPProvider(mcp_client=fake)]),
        policy=ToolPolicyEngine(OCP_RULES),
        llm=llm,
    )
    state = create_initial_state()
    state["current_question"] = "Is anything unhealthy in app-backend?"
    result = await graph.ainvoke(
        state, config={"configurable": {"thread_id": "anonymous:force-depth"}}
    )

    names = [c[0] for c in fake.calls]
    assert "pods_list_in_namespace" in names
    assert any(n in names for n in ("events_list", "pods_log", "pods_get"))
    assistant = [
        m for m in result["messages_recent"] if m["role"] == "assistant"
    ][-1]["content"]
    assert "## Finding" in assistant
