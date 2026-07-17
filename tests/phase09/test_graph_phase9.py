"""TC-97: end-to-end OCP graph includes playbook suggestions in final answer."""

import pytest

from app.agent.graph import build_graph
from app.tools.policy import ToolPolicyEngine
from app.tools.policy_rules import OCP_RULES
from app.tools.providers.ocp_mcp import OCPMCPProvider
from app.tools.registry import ProviderRegistry
from tests.phase03.fake_llm import FakeLLM, answer, tool_call
from tests.phase07.fake_mcp import FakeMCPClient, HEALTHY_POD_LIST


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["sanicetve1-dev"])


async def test_healthy_namespace_answer_includes_playbook(store, ocp_env):
    fake = FakeMCPClient()
    registry = ProviderRegistry([OCPMCPProvider(mcp_client=fake)])
    graph = build_graph(
        store,
        registry=registry,
        policy=ToolPolicyEngine(OCP_RULES),
        llm=FakeLLM(
            [
                tool_call(
                    "ocp-mcp__pods_list",
                    {"namespace": "sanicetve1-dev"},
                    "call_1",
                ),
                answer(
                    "## Finding\nPods in sanicetve1-dev look healthy.\n\n"
                    "## Evidence\n"
                    f"- build pod Completed; app pod Running\n\n"
                    "## Assessment\nNo failing workloads.\n\n"
                    "## Operator actions\nNone\n\n"
                    "## Risk\nread-only"
                ),
                # force may run resources_list then ask the model again
                answer(
                    "## Finding\nPods in sanicetve1-dev look healthy.\n\n"
                    "## Evidence\n- build pod Completed; app pod Running\n\n"
                    "## Assessment\nNo failing workloads.\n\n"
                    "## Operator actions\nNone\n\n"
                    "## Risk\nread-only"
                ),
            ]
        ),
    )
    from app.agent.state import create_initial_state

    state = create_initial_state()
    state["current_question"] = "list pods in sanicetve1-dev"
    result = await graph.ainvoke(
        state, config={"configurable": {"thread_id": "anonymous:p9-graph"}}
    )
    assistant = [
        m for m in result["messages_recent"] if m["role"] == "assistant"
    ][-1]["content"]
    assert "Playbook (build_pod_completed)" in assistant
    assert "Playbook (healthy_no_failure)" in assistant
    assert any(
        f["key"] == "severity" and f["value"] == "info"
        for f in result["facts"]
        if "build" in f["subject"]
    )
