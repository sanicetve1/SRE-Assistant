"""OCPMCPProvider — wraps openshift-mcp-server via MCPClient.

Phase 7 provider swap: same ToolProvider interface as MockMathProvider.
The graph, policy engine, and FactExtractor profile change — not the nodes.
"""

import json
import logging
import re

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
        args = normalize_tool_args(name, args)
        mcp_name, mcp_args = _adapt_tool_call(name, args)
        raw = await self._client.call_tool(mcp_name, mcp_args)
        parsed = _parse_tool_output(raw)
        parsed = _normalize_structured_output(name, args, parsed)
        return _normalize_empty_list(name, args, parsed)


_NAMESPACE_SCOPED_TOOLS = frozenset(
    {
        "pods_list",
        "pods_list_in_namespace",
        "pods_get",
        "pods_log",
        "events_list",
        "resources_list",
    }
)


def default_watch_namespace() -> str | None:
    from app import config as app_config

    if len(app_config.WATCH_NAMESPACES) == 1:
        return app_config.WATCH_NAMESPACES[0]
    return None


def normalize_tool_args(name: str, args: dict) -> dict:
    """Fill missing namespace from WATCH_NAMESPACES for namespace-scoped tools."""
    if name not in _NAMESPACE_SCOPED_TOOLS:
        return args
    out = dict(args)
    if not out.get("namespace"):
        default_ns = default_watch_namespace()
        if default_ns:
            out["namespace"] = default_ns
    return out


def _adapt_tool_call(name: str, args: dict) -> tuple[str, dict]:
    """Map agent-friendly tool calls to MCP tools that work on restricted clusters.

    kubernetes-mcp-server's pods_list scans all namespaces and fails on sandbox
    accounts. When a namespace is known, use pods_list_in_namespace instead.
    """
    if name != "pods_list":
        return name, args

    ns = args.get("namespace") or default_watch_namespace()
    if not ns:
        return name, args

    mcp_args = {k: v for k, v in args.items() if k != "namespace"}
    mcp_args["namespace"] = ns
    return "pods_list_in_namespace", mcp_args


def _normalize_empty_list(name: str, args: dict, output: str | dict | list):
    """MCP often returns an empty string for zero results — make that explicit."""
    ns = args.get("namespace") or default_watch_namespace() or "unknown"
    is_pod_list = name in {"pods_list", "pods_list_in_namespace"} or (
        name == "resources_list" and args.get("kind") == "Pod"
    )
    if not is_pod_list:
        return output

    if output == "" or output == {}:
        return {
            "apiVersion": "v1",
            "kind": "List",
            "namespace": ns,
            "items": [],
            "summary": f"No pods found in namespace '{ns}'.",
        }
    if isinstance(output, dict) and output.get("items") == []:
        output = dict(output)
        output.setdefault("namespace", ns)
        output.setdefault(
            "summary", f"No pods found in namespace '{ns}'."
        )
        return output
    return output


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


_TABLE_FAILING_REASONS = frozenset(
    {"CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull", "Error", "OOMKilled"}
)


def _normalize_structured_output(
    name: str, args: dict, output: str | dict | list
) -> str | dict | list:
    """Convert MCP kubectl table text into JSON the fact extractor understands."""
    is_pod_list = name in {"pods_list", "pods_list_in_namespace"} or (
        name == "resources_list" and args.get("kind") == "Pod"
    )
    if is_pod_list and isinstance(output, str):
        ns = args.get("namespace") or default_watch_namespace()
        structured = _parse_pod_list_table(output, ns)
        if structured is not None:
            return structured
    return output


def _parse_pod_list_table(text: str, namespace: str | None = None) -> dict | None:
    """Parse openshift-mcp-server pod list tables into a v1 List object."""
    if not text.strip().startswith("NAMESPACE"):
        return None
    lines = [line for line in text.strip().splitlines() if line.strip()]
    if len(lines) < 2:
        return None

    items: list[dict] = []
    for line in lines[1:]:
        cols = re.split(r"\s{2,}", line.strip())
        if len(cols) < 6 or cols[2] != "Pod":
            continue
        ns, name, ready, status = cols[0], cols[3], cols[4], cols[5]
        items.append(_pod_dict_from_table_row(ns, name, ready, status))

    if not items:
        return None

    ns = namespace or items[0]["metadata"].get("namespace") or ""
    return {"apiVersion": "v1", "kind": "List", "namespace": ns, "items": items}


def _pod_dict_from_table_row(ns: str, name: str, ready: str, status: str) -> dict:
    is_ready = ready.startswith("1/")
    container_statuses: list[dict] = []

    if status in _TABLE_FAILING_REASONS:
        phase = "Running" if status == "CrashLoopBackOff" else "Pending"
        container_statuses.append(
            {
                "name": "main",
                "ready": is_ready,
                "state": {"waiting": {"reason": status}},
            }
        )
    elif status == "Completed":
        phase = "Completed"
    elif status == "Running":
        phase = "Running"
        container_statuses.append(
            {"name": "main", "ready": is_ready, "state": {"running": {}}}
        )
    elif status in {"Pending", "Failed", "Unknown"}:
        phase = status
    else:
        phase = "Pending"

    pod: dict = {
        "metadata": {"name": name, "namespace": ns},
        "status": {"phase": phase},
    }
    if container_statuses:
        pod["status"]["containerStatuses"] = container_statuses
    return pod
