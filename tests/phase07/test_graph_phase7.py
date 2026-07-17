"""TC-43/TC-44: end-to-end OCP graph with FakeMCP + FakeLLM."""

import pytest
from langchain_core.messages import SystemMessage

from app.agent.graph import build_graph
from app.agent.orchestrator import run_turn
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
    monkeypatch.setattr(
        "app.config.WATCH_NAMESPACES", ["app-backend", "app-frontend"]
    )


def _ocp_graph(store, llm):
    fake = FakeMCPClient()
    registry = ProviderRegistry([OCPMCPProvider(mcp_client=fake)])
    return build_graph(
        store,
        registry=registry,
        policy=ToolPolicyEngine(OCP_RULES),
        llm=llm,
    ), fake


async def test_investigation_turn_extracts_failing_pod(store, ocp_env):
    """Gate C core: pods_list -> failing pod in active_subjects + facts."""
    llm = FakeLLM(
        [
            tool_call(
                "ocp-mcp__pods_list", {"namespace": "app-backend"}, "call_1"
            ),
            # Force-gathering may request logs/events/get before accepting an answer
            answer("continuing"),
            answer("continuing"),
            answer("continuing"),
            answer("redis-abc in app-backend is in CrashLoopBackOff."),
        ]
    )
    graph, fake = _ocp_graph(store, llm)
    from app.agent.state import create_initial_state

    state = create_initial_state()
    state["current_question"] = "which pod has failed in app-backend?"
    result = await graph.ainvoke(
        state, config={"configurable": {"thread_id": "anonymous:p7-gate"}}
    )
    assert fake.calls[0] == (
        "pods_list_in_namespace",
        {"namespace": "app-backend"},
    )
    assert any(s["name"] == "redis-abc" for s in result["active_subjects"])
    assert any(
        f["key"] == "event" or f["key"] == "phase" for f in result["facts"]
    )


async def test_follow_up_pod_memory_in_prompt(store, ocp_env):
    """Turn 2: 'this pod' memory block includes payment-service-xyz facts."""
    thread = "anonymous:p7-followup"
    graph1, _ = _ocp_graph(
        store,
        FakeLLM(
            [
                tool_call(
                    "ocp-mcp__pods_get",
                    {"name": "payment-service-xyz", "namespace": "app-backend"},
                ),
                answer("Pod is running."),
                answer("Pod is running."),
            ]
        ),
    )
    from app.agent.state import create_initial_state

    s1 = create_initial_state()
    s1["current_question"] = "get payment-service-xyz in app-backend"
    await graph1.ainvoke(s1, config={"configurable": {"thread_id": thread}})

    llm2 = FakeLLM(
        [
            tool_call(
                "ocp-mcp__pods_get",
                {"name": "payment-service-xyz", "namespace": "app-backend"},
            ),
            answer("Memory request is 512Mi."),
            answer("Memory request is 512Mi."),
        ]
    )
    graph2, _ = _ocp_graph(store, llm2)
    s2 = create_initial_state()
    s2["current_question"] = "what is the memory request for this pod?"
    await graph2.ainvoke(s2, config={"configurable": {"thread_id": thread}})

    memory = next(
        m.content
        for m in llm2.captured_prompts[0]
        if isinstance(m, SystemMessage) and "Session memory" in m.content
    )
    assert "payment-service-xyz" in memory
    assert "memory_request" in memory or "512Mi" in memory


async def test_blocked_delete_reported(store, ocp_env):
    """LLM requests pods_delete -> policy blocks, error fed back."""
    llm = FakeLLM(
        [
            tool_call(
                "ocp-mcp__pods_delete",
                {"name": "redis-abc", "namespace": "app-backend"},
            ),
            answer("I cannot delete pods — read-only mode."),
        ]
    )
    graph, _ = _ocp_graph(store, llm)
    from app.agent.state import create_initial_state

    state = create_initial_state()
    state["current_question"] = "delete the failing pod"
    result = await graph.ainvoke(
        state, config={"configurable": {"thread_id": "anonymous:p7-block"}}
    )
    assistant = [
        m for m in result["messages_recent"] if m["role"] == "assistant"
    ][-1]["content"]
    assert "cannot delete" in assistant.lower() or "read-only" in assistant.lower()
