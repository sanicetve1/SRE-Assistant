"""Structured PolicyRule config per Architecture-nodes.md Section 9.

Phase 2 rules: mock-math read tools only. Anything not listed is DENIED.
"""

from typing import TypedDict


class PolicyRule(TypedDict):
    provider: str  # "mock-math" or "*"
    tool: str  # "add" or "*"
    category: str  # "read" | "diagnostic" | "write" | "exec"
    scope: str  # "cluster" | "namespace" | "deny"
    namespaces: list[str]  # Phase 2 RBAC placeholder; empty = unrestricted


PHASE2_RULES: list[PolicyRule] = [
    PolicyRule(
        provider="mock-math", tool="add", category="read", scope="cluster", namespaces=[]
    ),
    PolicyRule(
        provider="mock-math",
        tool="subtract",
        category="read",
        scope="cluster",
        namespaces=[],
    ),
]

# Phase 7: OCP MCP read-only allowlist (Architecture-nodes.md Section 9)
OCP_RULES: list[PolicyRule] = [
    # Allowed read/diagnostic tools (namespace scope enforced in policy engine)
    PolicyRule(provider="ocp-mcp", tool="pods_list", category="read", scope="namespace", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="pods_list_in_namespace", category="read", scope="namespace", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="pods_get", category="read", scope="namespace", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="pods_log", category="read", scope="namespace", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="events_list", category="read", scope="namespace", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="resources_list", category="read", scope="namespace", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="resources_get", category="read", scope="namespace", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="namespaces_list", category="read", scope="cluster", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="projects_list", category="read", scope="cluster", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="nodes_top", category="diagnostic", scope="cluster", namespaces=[]),
    # Explicit denials for mutating tools (even if MCP exposes them)
    PolicyRule(provider="ocp-mcp", tool="pods_delete", category="write", scope="deny", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="pods_exec", category="exec", scope="deny", namespaces=[]),
    PolicyRule(provider="ocp-mcp", tool="pods_run", category="exec", scope="deny", namespaces=[]),
    PolicyRule(
        provider="ocp-mcp",
        tool="resources_create_or_update",
        category="write",
        scope="deny",
        namespaces=[],
    ),
]

# Categories permitted in the current phase (write/exec arrive in Phase 3+)
ALLOWED_CATEGORIES: set[str] = {"read", "diagnostic"}
