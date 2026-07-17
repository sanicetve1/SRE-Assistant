"""TC-127–TC-129: MCP pod table parsing feeds Phase 11 suggested commands."""

import pytest

from app.agent.nodes.format_answer import format_answer
from app.agent.suggested_actions import build_suggested_actions
from app.agent.state import create_initial_state
from app.tools.providers.ocp_mcp import (
    _normalize_structured_output,
    _parse_pod_list_table,
)
from tests.phase07.fake_mcp import SANICETVE1_POD_TABLE


@pytest.fixture
def ocp_env(monkeypatch):
    monkeypatch.setattr("app.config.TOOL_PROVIDERS", ["ocp-mcp"])
    monkeypatch.setattr("app.config.FACT_EXTRACTOR_PROFILE", "ocp")
    monkeypatch.setattr("app.config.WATCH_NAMESPACES", ["sanicetve1-dev"])


def test_parse_pod_list_table_extracts_image_pull_pod():
    parsed = _parse_pod_list_table(SANICETVE1_POD_TABLE, "sanicetve1-dev")
    assert parsed is not None
    names = {item["metadata"]["name"] for item in parsed["items"]}
    assert "test-imagepull" in names
    failing = next(
        item for item in parsed["items"] if item["metadata"]["name"] == "test-imagepull"
    )
    waiting = failing["status"]["containerStatuses"][0]["state"]["waiting"]
    assert waiting["reason"] == "ImagePullBackOff"


def test_normalize_structured_output_converts_mcp_table(ocp_env):
    structured = _normalize_structured_output(
        "pods_list_in_namespace",
        {"namespace": "sanicetve1-dev"},
        SANICETVE1_POD_TABLE,
    )
    assert isinstance(structured, dict)
    assert structured["kind"] == "List"
    assert len(structured["items"]) == 3


def test_suggested_actions_from_pods_list_in_namespace_table(ocp_env):
    table_output = _normalize_structured_output(
        "pods_list_in_namespace",
        {"namespace": "sanicetve1-dev"},
        SANICETVE1_POD_TABLE,
    )
    state = create_initial_state()
    state["evidence_this_turn"] = [
        {
            "tool": "ocp-mcp:pods_list_in_namespace",
            "args": {"namespace": "sanicetve1-dev"},
            "ok": True,
            "output": table_output,
        },
        {
            "tool": "ocp-mcp:events_list",
            "args": {"namespace": "sanicetve1-dev"},
            "ok": True,
            "output": "yaml events",
        },
    ]
    actions = build_suggested_actions(state)
    commands = [a["command"] for a in actions]
    assert any("test-imagepull" in c or "app=test-playbook" in c or "delete pod" in c for c in commands)
    # Remediation card (operator), not a failed-tool inventory leftover
    assert any(a["risk"] == "operator" for a in actions)


async def test_format_answer_populates_actions_from_mcp_table(ocp_env):
    table_output = _normalize_structured_output(
        "pods_list_in_namespace",
        {"namespace": "sanicetve1-dev"},
        SANICETVE1_POD_TABLE,
    )
    state = create_initial_state()
    state["status"] = "answering"
    state["final_answer"] = "## Finding\nUnhealthy pod.\n\n## Risk\nread-only"
    state["evidence_this_turn"] = [
        {
            "tool": "ocp-mcp:pods_list_in_namespace",
            "args": {"namespace": "sanicetve1-dev"},
            "ok": True,
            "output": table_output,
        }
    ]
    await format_answer(state, config={"configurable": {"thread_id": "t"}})
    assert len(state["suggested_actions"]) >= 1
    assert state["suggested_actions"][0]["command"].startswith("oc ")
