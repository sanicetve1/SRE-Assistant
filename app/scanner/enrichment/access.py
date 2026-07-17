"""Access classifier for enrichment reads.

Every optional cluster read in this track goes through :func:`guarded_call` so a
denied or unreachable read becomes an explicit :class:`AccessState` instead of
raising into the dashboard scan. This is what lets each card say *why* a value
is missing ("Access denied (RBAC)", "Unavailable") on a real cluster.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from app.connection.errors import (
    AccessDeniedError,
    ClusterUnavailableError,
    format_api_error_message,
)
from app.schemas.app_resources import AccessState

logger = logging.getLogger(__name__)


def classify_error(exc: BaseException) -> AccessState:
    """Map an exception to the access state the UI should show."""
    if isinstance(exc, AccessDeniedError):
        return "rbac_denied"
    return "unavailable"


def guarded_call(
    fn: Callable[..., Any] | None,
    *args: Any,
    **kwargs: Any,
) -> tuple[AccessState, Any, str | None]:
    """Run ``fn(*args, **kwargs)`` and classify the outcome.

    Returns ``(state, data, note)`` where:
      * success            → ``("ok", <return value>, None)``
      * ``fn is None``      → ``("unavailable", None, "not supported")`` (client
        lacks this method — never raises)
      * ``AccessDeniedError`` → ``("rbac_denied", None, <message>)``
      * anything else      → ``("unavailable", None, <message>)``

    This function never raises; enrichment is strictly best-effort.
    """
    if fn is None:
        return "unavailable", None, "not supported by client"
    try:
        return "ok", fn(*args, **kwargs), None
    except AccessDeniedError as exc:
        return "rbac_denied", None, format_api_error_message(exc)
    except ClusterUnavailableError as exc:
        return "unavailable", None, format_api_error_message(exc)
    except Exception as exc:  # noqa: BLE001 - best-effort, must not break scan
        logger.warning("enrichment read failed: %s", exc)
        return "unavailable", None, str(exc)[:200]
