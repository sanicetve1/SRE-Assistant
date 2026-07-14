"""Thin async client for openshift-mcp-server (Streamable HTTP, path /mcp).

Implements MCP session handshake (initialize → notifications/initialized) and
parses SSE (`event: message` / `data: {...}`) responses from kubernetes-mcp-server.
Inject a fake client in tests — no cluster required.
"""

import json
import logging
from typing import Any, Protocol

import httpx

logger = logging.getLogger(__name__)

_MCP_PROTOCOL_VERSION = "2025-03-26"
_CLIENT_INFO = {"name": "ocp-agent", "version": "1.0.0"}


class MCPClientProtocol(Protocol):
    async def list_tools(self) -> list[dict]: ...
    async def call_tool(self, name: str, arguments: dict) -> Any: ...


def normalize_mcp_url(url: str) -> str:
    base = url.rstrip("/")
    return base if base.endswith("/mcp") else f"{base}/mcp"


def parse_mcp_response_body(text: str) -> dict:
    """Parse JSON or Streamable HTTP SSE payload into a JSON-RPC object."""
    stripped = text.strip()
    if not stripped:
        return {}
    if stripped.startswith("event:") or "\ndata:" in stripped or stripped.startswith("data:"):
        return _parse_sse_json(stripped)
    return json.loads(stripped)


def _parse_sse_json(text: str) -> dict:
    for line in text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    raise ValueError(f"No SSE data payload in MCP response: {text[:200]}")


class MCPClient:
    def __init__(self, base_url: str, timeout: float = 60.0) -> None:
        self._url = normalize_mcp_url(base_url)
        self._timeout = timeout
        self._req_id = 0
        self._session_id: str | None = None
        self._initialized = False

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    def _headers(self, *, include_session: bool = True) -> dict[str, str]:
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        if include_session and self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        return headers

    async def _ensure_initialized(self, client: httpx.AsyncClient) -> None:
        if self._initialized:
            return

        init_id = self._next_id()
        resp = await client.post(
            self._url,
            json={
                "jsonrpc": "2.0",
                "id": init_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": _MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": _CLIENT_INFO,
                },
            },
            headers=self._headers(include_session=False),
        )
        resp.raise_for_status()
        self._session_id = resp.headers.get("mcp-session-id") or resp.headers.get(
            "Mcp-Session-Id"
        )
        if not self._session_id:
            raise RuntimeError("MCP initialize did not return Mcp-Session-Id header")

        body = parse_mcp_response_body(resp.text)
        if "error" in body:
            err = body["error"]
            raise RuntimeError(
                f"MCP initialize failed: {err.get('message', err)} (code {err.get('code')})"
            )

        note_resp = await client.post(
            self._url,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers=self._headers(),
        )
        note_resp.raise_for_status()
        self._initialized = True
        logger.info("MCP session initialized at %s", self._url)

    async def _rpc(self, method: str, params: dict | None = None) -> dict:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            await self._ensure_initialized(client)
            payload: dict[str, Any] = {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": method,
            }
            if params is not None:
                payload["params"] = params

            resp = await client.post(
                self._url,
                json=payload,
                headers=self._headers(),
            )
            resp.raise_for_status()
            if resp.status_code == 202 and not resp.text.strip():
                return {}
            body = parse_mcp_response_body(resp.text)

        if "error" in body:
            err = body["error"]
            raise RuntimeError(
                f"MCP {method} failed: {err.get('message', err)} (code {err.get('code')})"
            )
        return body.get("result", {})

    async def list_tools(self) -> list[dict]:
        tools: list[dict] = []
        cursor: str | None = None
        while True:
            params = {"cursor": cursor} if cursor else {}
            result = await self._rpc("tools/list", params or None)
            tools.extend(result.get("tools", []))
            cursor = result.get("nextCursor")
            if not cursor:
                break
        logger.info("MCP list_tools: %d tool(s) from %s", len(tools), self._url)
        return tools

    async def call_tool(self, name: str, arguments: dict) -> Any:
        result = await self._rpc(
            "tools/call", {"name": name, "arguments": arguments}
        )
        if result.get("isError"):
            text = _content_text(result.get("content", []))
            raise RuntimeError(f"MCP tool '{name}' error: {text}")
        return _content_text(result.get("content", []))


def _content_text(content: list) -> str:
    """Flatten MCP content blocks to a single string."""
    parts = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
        elif isinstance(block, str):
            parts.append(block)
    return "\n".join(parts) if parts else ""
