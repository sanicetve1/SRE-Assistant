"""TC-124–TC-126: SSE and API carry suggested_actions."""

import pytest
from langchain_core.messages import SystemMessage

from app.agent.graph import build_graph
from app.agent.state import create_initial_state
from app.web.events import EventTracker, events_from_update
from app.web.server import app
from fastapi.testclient import TestClient
from app.tools.policy import ToolPolicyEngine
from app.tools.policy_rules import OCP_RULES
from app.tools.providers.ocp_mcp import OCPMCPProvider
from app.tools.registry import ProviderRegistry
from tests.phase03.fake_llm import FakeLLM, answer, tool_call
from tests.phase06.test_sse_endpoint import _parse_sse
from tests.phase07.fake_mcp import FakeMCPClient, POD_LIST


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["app-backend"])


def test_answer_event_includes_suggested_actions():
    state = create_initial_state()
    state["final_answer"] = "report"
    state["status"] = "answering"
    state["suggested_actions"] = [
        {
            "action": "Tail pod logs",
            "command": "oc logs -n app-backend redis-abc --tail=50",
            "reason": "crash_loop_backoff: test",
            "risk": "read-only",
        }
    ]
    events = events_from_update("format_answer", state, EventTracker())
    assert events[0][0] == "answer"
    assert len(events[0][1]["suggested_actions"]) == 1
    assert "redis-abc" in events[0][1]["suggested_actions"][0]["command"]


async def test_graph_format_answer_includes_suggested_actions(store, ocp_env):
    fake = FakeMCPClient()
    llm = FakeLLM(
        [
            tool_call("ocp-mcp__pods_list", {"namespace": "app-backend"}, "call_1"),
            answer("## Finding\nearly\n\n## Risk\nread-only"),
            answer("## Finding\nearly\n\n## Risk\nread-only"),
            answer("## Finding\nearly\n\n## Risk\nread-only"),
            answer(
                "## Finding\nredis-abc failing.\n\n## Evidence\n- pods\n\n"
                "## Assessment\nCrash loop.\n\n## Operator actions\n"
                "1. Fix app then restart pod.\n\n"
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
    state["current_question"] = "what failed in app-backend?"
    format_updates = []
    async for chunk in graph.astream(
        state, config={"configurable": {"thread_id": "anonymous:p11-graph"}}
    ):
        if "format_answer" in chunk:
            format_updates.append(chunk["format_answer"])

    assert format_updates
    actions = format_updates[-1].get("suggested_actions", [])
    assert len(actions) >= 1
    assert any("redis-abc" in a["command"] for a in actions)


def test_json_chat_returns_suggested_actions(ocp_env, monkeypatch):
    """POST /api/chat includes suggested_actions when OCP investigation runs."""
    from app.web import server as web_server

    async def fake_run_turn(thread_id, message, store=None, llm=None, **kwargs):
        state = create_initial_state()
        state["turn_count"] = 1
        state["messages_recent"] = [
            {"role": "user", "content": message, "turn": 1},
            {"role": "assistant", "content": "ok", "turn": 1},
        ]
        state["suggested_actions"] = [
            {
                "action": "List pods",
                "command": "oc get pods -n app-backend",
                "reason": "test",
                "risk": "read-only",
            }
        ]
        return state

    monkeypatch.setattr(web_server, "run_turn", fake_run_turn)
    client = TestClient(app)
    res = client.post(
        "/api/chat",
        json={"thread_id": "anonymous:p11-json", "message": "list pods"},
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["suggested_actions"]) == 1
    assert body["suggested_actions"][0]["command"].startswith("oc ")
