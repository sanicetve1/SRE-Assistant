"""OCPMCPProvider — wraps openshift-mcp-server via MCPClient.

Phase 7 provider swap: same ToolProvider interface as MockMathProvider.
The graph, policy engine, and FactExtractor profile change — not the nodes.
"""

import json
import logging

from app.tools.base import ToolSchema
from app.tools.mcp_client import MCPClient, MCPClientProtocol
from app.tools.ocp_tools import (
    OCP_ALLOWED_TOOLS,
    OCP_TOOL_CATEGORIES,
    OCP_TOOL_PARAMS,
)

logger = logging.getLogger(__name__)


class OCPMCPProvider:
    name = "ocp-mcp"

    def __init__(self, mcp_client: MCPClientProtocol | None = None) -> None:
        from app.config import MCP_SERVER_URL

        self._client = mcp_client or MCPClient(MCP_SERVER_URL)
        self._tool_cache: list[ToolSchema] | None = None

    async def list_tools(self) -> list[ToolSchema]:
        if self._tool_cache is not None:
            return self._tool_cache

        try:
            remote = await self._client.list_tools()
            schemas = [_mcp_tool_to_schema(t) for t in remote if t["name"] in OCP_ALLOWED_TOOLS]
        except Exception as exc:
            logger.warning(
                "OCPMCPProvider: MCP discovery failed (%s); using static allowlist",
                exc,
            )
            schemas = [_static_schema(name) for name in sorted(OCP_ALLOWED_TOOLS)]

        self._tool_cache = schemas
        return schemas

    async def call_tool(self, name: str, args: dict):
        mcp_name, mcp_args = _adapt_tool_call(name, args)
        raw = await self._client.call_tool(mcp_name, mcp_args)
        return _parse_tool_output(raw)


def _adapt_tool_call(name: str, args: dict) -> tuple[str, dict]:
    """Map agent-friendly tool calls to MCP tools that work on restricted clusters.

    kubernetes-mcp-server's pods_list scans all namespaces and fails on sandbox
    accounts. When a namespace is known, use resources_list instead.
    """
    from app import config as app_config

    if name != "pods_list":
        return name, args

    ns = args.get("namespace")
    if not ns and len(app_config.WATCH_NAMESPACES) == 1:
        ns = app_config.WATCH_NAMESPACES[0]
    if not ns:
        return name, args

    adapted = {
        "apiVersion": "v1",
        "kind": "Pod",
        "namespace": ns,
    }
    return "resources_list", adapted


def _static_schema(name: str) -> ToolSchema:
    return ToolSchema(
        name=name,
        qualified_name=f"ocp-mcp:{name}",
        description=f"OpenShift/Kubernetes {name.replace('_', ' ')}",
        parameters=OCP_TOOL_PARAMS.get(name, {"type": "object", "properties": {}}),
        category=OCP_TOOL_CATEGORIES[name],
    )


def _mcp_tool_to_schema(mcp_tool: dict) -> ToolSchema:
    name = mcp_tool["name"]
    return ToolSchema(
        name=name,
        qualified_name=f"ocp-mcp:{name}",
        description=mcp_tool.get("description") or f"OpenShift/Kubernetes {name}",
        parameters=mcp_tool.get("inputSchema")
        or OCP_TOOL_PARAMS.get(name, {"type": "object", "properties": {}}),
        category=OCP_TOOL_CATEGORIES.get(name, "read"),
    )


def _parse_tool_output(raw) -> str | dict | list:
    """Normalize MCP text output — parse JSON when possible."""
    if not isinstance(raw, str):
        return raw
    text = raw.strip()
    if not text:
        return raw
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return raw
