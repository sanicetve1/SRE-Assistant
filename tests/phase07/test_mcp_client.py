"""TC-45: MCP URL normalization and SSE response parsing."""

import pytest

from app.tools.mcp_client import normalize_mcp_url, parse_mcp_response_body
from app.tools.providers.ocp_mcp import _adapt_tool_call


def test_appends_mcp_path():
    assert normalize_mcp_url("http://localhost:8080") == "http://localhost:8080/mcp"
    assert normalize_mcp_url("http://localhost:8080/") == "http://localhost:8080/mcp"
    assert normalize_mcp_url("http://localhost:8080/mcp") == "http://localhost:8080/mcp"


def test_parse_sse_json_rpc_body():
    body = (
        "event: message\n"
        'data: {"jsonrpc":"2.0","id":1,"result":{"tools":[{"name":"pods_list"}]}}\n'
    )
    parsed = parse_mcp_response_body(body)
    assert parsed["result"]["tools"][0]["name"] == "pods_list"


def test_parse_plain_json_body():
    parsed = parse_mcp_response_body('{"jsonrpc":"2.0","id":1,"result":{}}')
    assert parsed["result"] == {}


def test_pods_list_with_namespace_maps_to_resources_list(monkeypatch):
    monkeypatch.setattr(
        "app.config.WATCH_NAMESPACES",
        ["sanicetve1-dev"],
    )
    name, args = _adapt_tool_call("pods_list", {"namespace": "sanicetve1-dev"})
    assert name == "resources_list"
    assert args == {
        "apiVersion": "v1",
        "kind": "Pod",
        "namespace": "sanicetve1-dev",
    }


def test_pods_list_defaults_namespace_from_watch_list(monkeypatch):
    monkeypatch.setattr(
        "app.config.WATCH_NAMESPACES",
        ["sanicetve1-dev"],
    )
    name, args = _adapt_tool_call("pods_list", {})
    assert name == "resources_list"
    assert args["namespace"] == "sanicetve1-dev"