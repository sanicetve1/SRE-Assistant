"""E7 — allowlisted mutation execution after human approval."""

from __future__ import annotations

import logging
import re
from typing import Any, Callable

logger = logging.getLogger(__name__)

# Allowlist: scale deploy/sts, or delete a single pod (restart).
_SCALE_RE = re.compile(
    r"^oc\s+scale\s+(?:deploy|deployment|deployment\.apps|sts|statefulset|statefulset\.apps)/"
    r"(?P<name>[A-Za-z0-9][A-Za-z0-9_.-]*)\s+.*?--replicas=(?P<replicas>\d+)\b",
    re.IGNORECASE,
)
_DELETE_POD_RE = re.compile(
    r"^oc\s+delete\s+pod\s+(?P<name>[A-Za-z0-9][A-Za-z0-9_.-]*)\b",
    re.IGNORECASE,
)


def parse_allowlisted_mutation(command: str) -> dict[str, Any] | None:
    cmd = " ".join((command or "").split())
    m = _SCALE_RE.search(cmd)
    if m:
        kind = "Deployment"
        low = cmd.lower()
        if "sts/" in low or "statefulset" in low:
            kind = "StatefulSet"
        return {
            "action": "scale",
            "kind": kind,
            "name": m.group("name"),
            "replicas": int(m.group("replicas")),
            "command": cmd,
        }
    m = _DELETE_POD_RE.search(cmd)
    if m:
        return {
            "action": "delete_pod",
            "kind": "Pod",
            "name": m.group("name"),
            "command": cmd,
        }
    return None


def execute_approved_command(
    *,
    command: str,
    namespace: str,
    client_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Execute an allowlisted command. Returns result dict; never raises."""
    parsed = parse_allowlisted_mutation(command)
    if not parsed:
        return {
            "executed": False,
            "error": "command not in allowlist (only oc scale deploy/sts and oc delete pod)",
            "command": command,
        }
    try:
        if client_factory is None:
            from app.connection.client import build_client

            client_factory = build_client
        client = client_factory()
        if parsed["action"] == "scale":
            fn = getattr(client, "scale_workload", None)
            if fn is None:
                return {"executed": False, "error": "client lacks scale_workload", "command": command}
            fn(namespace, parsed["kind"], parsed["name"], parsed["replicas"])
            return {"executed": True, "action": parsed, "command": command}
        if parsed["action"] == "delete_pod":
            fn = getattr(client, "delete_pod", None)
            if fn is None:
                return {"executed": False, "error": "client lacks delete_pod", "command": command}
            fn(namespace, parsed["name"])
            return {"executed": True, "action": parsed, "command": command}
        return {"executed": False, "error": "unsupported action", "command": command}
    except Exception as exc:
        logger.exception("approved execute failed")
        return {"executed": False, "error": str(exc), "command": command}
