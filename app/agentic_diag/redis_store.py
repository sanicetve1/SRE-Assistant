"""Optional Redis persistence for agentic deep-diagnosis job state."""

from __future__ import annotations

import json
import logging

from app import config as app_config

logger = logging.getLogger(__name__)


class RedisJobStore:
    def __init__(self) -> None:
        self._enabled = bool(app_config.DASHBOARD_AGENTIC_USE_REDIS)
        self._client = None
        if not self._enabled:
            return
        try:
            import redis  # type: ignore

            self._client = redis.Redis.from_url(
                app_config.DASHBOARD_AGENTIC_REDIS_URL,
                decode_responses=True,
            )
            self._client.ping()
        except Exception as exc:
            logger.warning("agentic redis disabled: %s", exc)
            self._client = None

    @property
    def active(self) -> bool:
        return self._client is not None

    def write_job(self, key: str, payload: dict) -> None:
        if self._client is None:
            return
        ttl = max(30, int(app_config.DASHBOARD_AGENTIC_QUEUE_TTL_SEC))
        try:
            self._client.setex(f"agentic:job:{key}", ttl, json.dumps(payload))
        except Exception as exc:
            logger.warning("agentic redis write failed: %s", exc)
