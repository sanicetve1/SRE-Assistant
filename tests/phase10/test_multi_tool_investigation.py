"""TC-113–TC-115: multi-tool OCP investigation loop."""

import pytest
from langchain_core.messages import SystemMessage

from app.agent.graph import build_graph
from app.agent.prompts import get_system_prompt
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
        "app.config.WATCH_NAMESPACES", ["app-backend", "sanicetve1-dev"]
    )


def test_ocp_prompt_requires_multi_tool_depth(ocp_env):
    prompt = get_system_prompt()
    assert "Investigation depth" in prompt
    assert "events_list" in prompt
    assert "Investigation playbook hints" in prompt


async def test_unhealthy_question_runs_two_tools_before_answer(store, ocp_env):
    """Gate: pods_list then events_list before final answer."""
    fake = FakeMCPClient()
    llm = FakeLLM(
        [
            tool_call(
                "ocp-mcp__pods_list",
                {"namespace": "app-backend"},
                "call_1",
            ),
            tool_call(
                "ocp-mcp__events_list",
                {"namespace": "app-backend"},
                "call_2",
            ),
            answer(
                "## Finding\nredis-abc is in CrashLoopBackOff.\n\n"
                "## Evidence\n- pods_list: redis-abc failing\n"
                "- events_list: BackOff event\n\n"
                "## Assessment\nContainer crash loop.\n\n"
                "## Suggested next steps\n1. Check logs.\n\n"
                "## Risk\nread-only"
            ),
        ]
    )
    registry = ProviderRegistry([OCPMCPProvider(mcp_client=fake)])
    graph = build_graph(
        store,
        registry=registry,
        policy=ToolPolicyEngine(OCP_RULES),
        llm=llm,
    )
    from app.agent.state import create_initial_state

    state = create_initial_state()
    state["current_question"] = "Is anything unhealthy in app-backend?"
    result = await graph.ainvoke(
        state, config={"configurable": {"thread_id": "anonymous:p10-multi"}}
    )

    assert len(fake.calls) == 2
    assert fake.calls[0][0] == "pods_list_in_namespace"
    assert fake.calls[1][0] == "events_list"
    assert len(llm.captured_prompts) == 3

    assistant = [
        m for m in result["messages_recent"] if m["role"] == "assistant"
    ][-1]["content"]
    assert "CrashLoopBackOff" in assistant or "redis-abc" in assistant


async def test_second_think_prompt_includes_playbook_hints(store, ocp_env):
    fake = FakeMCPClient()
    llm = FakeLLM(
        [
            tool_call(
                "ocp-mcp__pods_list",
                {"namespace": "app-backend"},
                "call_1",
            ),
            tool_call(
                "ocp-mcp__events_list",
                {"namespace": "app-backend"},
                "call_2",
            ),
            answer("## Finding\nDone.\n\n## Evidence\n- data\n\n"
                   "## Assessment\nok.\n\n## Suggested next steps\n1. None.\n\n"
                   "## Risk\nread-only"),
        ]
    )
    registry = ProviderRegistry([OCPMCPProvider(mcp_client=fake)])
    graph = build_graph(
        store,
        registry=registry,
        policy=ToolPolicyEngine(OCP_RULES),
        llm=llm,
    )
    from app.agent.state import create_initial_state

    state = create_initial_state()
    state["current_question"] = "investigate app-backend"
    await graph.ainvoke(
        state, config={"configurable": {"thread_id": "anonymous:p10-hints"}}
    )

    second_prompt = llm.captured_prompts[1]
    hint_msgs = [
        m.content
        for m in second_prompt
        if isinstance(m, SystemMessage)
        and "Active investigation playbooks" in m.content
    ]
    assert hint_msgs
    assert "crash_loop_backoff" in hint_msgs[0]
    assert "pods_log" in hint_msgs[0]
