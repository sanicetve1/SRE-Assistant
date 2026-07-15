"""Connection layer errors mapped to dashboard check statuses."""

from __future__ import annotations

import json


class ConnectionError(Exception):
    """Base connection error."""


class AccessDeniedError(ConnectionError):
    """RBAC denied the API call (403/401)."""


class ClusterUnavailableError(ConnectionError):
    """Cluster API unreachable or misconfigured."""


def format_api_error_message(exc: Exception) -> str:
    """Turn Kubernetes Status JSON bodies into a short human message."""
    text = str(exc).strip()
    if text.startswith("{"):
        try:
            data = json.loads(text)
            message = data.get("message") or data.get("reason")
            code = data.get("code")
            if message and code:
                return f"{message} (HTTP {code})"
            if message:
                return str(message)
        except json.JSONDecodeError:
            pass
    if text.lower().startswith("access denied:"):
        return format_api_error_message(text.split(":", 1)[1].strip())
    return text[:240]