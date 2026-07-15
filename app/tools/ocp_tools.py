"""OCP tool metadata: allowlist, categories, and JSON-schema stubs.

Only tools listed here get PolicyRule entries. The provider filters the
MCP server's full catalog down to this set.
"""

from typing import Any

# tool_name -> category (must match PolicyRule.category)
OCP_TOOL_CATEGORIES: dict[str, str] = {
    "pods_list": "read",
    "pods_list_in_namespace": "read",
    "pods_get": "read",
    "pods_log": "read",
    "events_list": "read",
    "resources_list": "read",
    "resources_get": "read",
    "namespaces_list": "read",
    "projects_list": "read",
    "nodes_top": "diagnostic",
    # Explicitly blocked (policy scope=deny) — listed for documentation
    "pods_delete": "write",
    "pods_exec": "exec",
    "pods_run": "exec",
    "resources_create_or_update": "write",
}

OCP_ALLOWED_TOOLS: set[str] = {
    name
    for name, cat in OCP_TOOL_CATEGORIES.items()
    if cat in {"read", "diagnostic"}
}

# Minimal parameter schemas when MCP discovery is unavailable (tests/fallback)
OCP_TOOL_PARAMS: dict[str, dict[str, Any]] = {
    "pods_list": {
        "type": "object",
        "properties": {"namespace": {"type": "string"}},
    },
    "pods_list_in_namespace": {
        "type": "object",
        "properties": {"namespace": {"type": "string"}},
    },
    "pods_get": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "namespace": {"type": "string"},
        },
        "required": ["name", "namespace"],
    },
    "pods_log": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "namespace": {"type": "string"},
            "container": {"type": "string"},
        },
        "required": ["name", "namespace"],
    },
    "events_list": {
        "type": "object",
        "properties": {"namespace": {"type": "string"}},
    },
    "resources_list": {
        "type": "object",
        "properties": {
            "apiVersion": {"type": "string"},
            "kind": {"type": "string"},
            "namespace": {"type": "string"},
        },
        "required": ["apiVersion", "kind"],
    },
    "resources_get": {
        "type": "object",
        "properties": {
            "apiVersion": {"type": "string"},
            "kind": {"type": "string"},
            "name": {"type": "string"},
            "namespace": {"type": "string"},
        },
        "required": ["apiVersion", "kind", "name"],
    },
    "namespaces_list": {"type": "object", "properties": {}},
    "projects_list": {"type": "object", "properties": {}},
    "nodes_top": {"type": "object", "properties": {}},
}
