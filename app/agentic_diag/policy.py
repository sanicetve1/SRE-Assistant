"""Read-only tool policy and budget checks for dashboard agentic diagnosis."""

from __future__ import annotations

from app import config as app_config

READONLY_ALLOWLIST = {
    "pods_list",
    "pods_get",
    "pods_log",
    "events_list",
    "resources_list",
    "resources_get",
    "routes_list",
    "services_list",
    "endpoints_list",
    "networkpolicies_list",
}


def ensure_allowed(tool: str) -> None:
    if tool not in READONLY_ALLOWLIST:
        raise RuntimeError(f"tool not allowlisted: {tool}")


def ensure_budget(used_calls: int) -> None:
    max_calls = max(1, int(app_config.DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS))
    if used_calls >= max_calls:
        raise RuntimeError("mcp budget exhausted")
