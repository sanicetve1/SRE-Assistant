"""Tool layer contracts per Architecture-nodes.md Section 8.

The graph never talks to a provider directly — everything goes through the
ProviderRegistry (namespaced tool IDs) guarded by the ToolPolicyEngine.
"""

from typing import Any, Protocol, TypedDict


class ToolSchema(TypedDict):
    name: str  # unqualified within provider, e.g. "add"
    qualified_name: str  # namespaced, e.g. "mock-math:add"
    description: str
    parameters: dict[str, Any]  # JSON-schema-style params
    category: str  # "read" | "diagnostic" | "write" | "exec"


class ToolResult(TypedDict):
    tool: str  # qualified name
    args: dict[str, Any]
    call_id: str | None  # LLM tool-call id (None in deterministic mode)
    ok: bool
    output: Any  # result value on success
    error: str | None  # error message on failure/denial


class ToolProvider(Protocol):
    name: str
    """Short identifier used as namespace prefix, e.g. 'mock-math'."""

    async def list_tools(self) -> list[ToolSchema]: ...

    async def call_tool(self, name: str, args: dict) -> Any:
        """Execute one tool. Name is unqualified (without namespace prefix)."""
        ...
