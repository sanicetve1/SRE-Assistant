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
    assert "YOU run every allowed read tool" in prompt
    assert "events_list" in prompt
    assert "Investigation playbook hints" in prompt
    assert "## Operator actions" in prompt


async def test_unhealthy_question_runs_two_tools_before_answer(store, ocp_env):
    """Gate: pods_list then more read tools before final answer."""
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
            # Extra premature answers absorbed by force-gathering (pods_log/pods_get)
            answer("## Finding\nearly\n\n## Risk\nread-only"),
            answer("## Finding\nearly\n\n## Risk\nread-only"),
            answer(
                "## Finding\nredis-abc is in CrashLoopBackOff.\n\n"
                "## Evidence\n- pods_list: redis-abc failing\n"
                "- events_list: BackOff event\n\n"
                "## Assessment\nContainer crash loop.\n\n"
                "## Operator actions\nNone\n\n"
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

    assert len(fake.calls) >= 2
    assert fake.calls[0][0] == "pods_list_in_namespace"
    names = [c[0] for c in fake.calls]
    assert "events_list" in names or "pods_log" in names or "pods_get" in names
    assert len(llm.captured_prompts) >= 2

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
            answer("## Finding\nearly\n\n## Risk\nread-only"),
            answer("## Finding\nearly\n\n## Risk\nread-only"),
            answer("## Finding\nDone.\n\n## Evidence\n- data\n\n"
                   "## Assessment\nok.\n\n## Operator actions\nNone\n\n"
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
