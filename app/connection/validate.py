"""Validate cluster connectivity on startup and for /api/connection/status."""

from __future__ import annotations

import logging

from app import config as app_config
from app.connection.errors import AccessDeniedError, ClusterUnavailableError, format_api_error_message
from app.connection.factory import build_client
from app.schemas.health import ConnectionStatus

logger = logging.getLogger(__name__)


def validate_connection() -> ConnectionStatus:
    """Probe cluster reachability; never raises — returns status for API/UI."""
    mode = app_config.CONNECTION_MODE
    namespaces = list(app_config.WATCH_NAMESPACES)

    try:
        client = build_client()
        version = client.server_version()
        return ConnectionStatus(
            mode=client.mode,
            reachable=True,
            cluster_version=version,
            message="Connected to cluster API",
            watch_namespaces=namespaces,
        )
    except AccessDeniedError as exc:
        logger.warning("connection validate: access denied (%s)", exc)
        return ConnectionStatus(
            mode=mode,
            reachable=False,
            cluster_version=None,
            message=f"Access denied: {format_api_error_message(exc)}",
            watch_namespaces=namespaces,
        )
    except ClusterUnavailableError as exc:
        logger.warning("connection validate: unavailable (%s)", exc)
        return ConnectionStatus(
            mode=mode,
            reachable=False,
            cluster_version=None,
            message=str(exc),
            watch_namespaces=namespaces,
        )
    except Exception as exc:
        logger.exception("connection validate: unexpected error")
        return ConnectionStatus(
            mode=mode,
            reachable=False,
            cluster_version=None,
            message=f"Connection error: {exc}",
            watch_namespaces=namespaces,
        )
