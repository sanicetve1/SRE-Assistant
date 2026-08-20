"""Bounded Elasticsearch query adapter for the RCA engine."""

from __future__ import annotations

import fnmatch
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from app import config

_ERROR_HINT = re.compile(r"\b(ERROR|FATAL|Exception|OutOfMemoryError)\b", re.IGNORECASE)


def elk_configured() -> bool:
    return bool(config.ELK_URL)


def allowed_indexes() -> list[str]:
    return [x.strip() for x in config.ELK_INDEX_ALLOWLIST.split(",") if x.strip()]


def resolve_index(index: str | None) -> str:
    name = (index or config.ELK_INDEX_DEFAULT or "").strip()
    if not name:
        raise ValueError("ELK index is required")
    validate_index(name)
    return name


def validate_index(index: str) -> None:
    if not index or index in {"*", "_all"} or ":" in index or index.startswith("."):
        raise ValueError("Index is not allowed")
    if not any(fnmatch.fnmatchcase(index, allowed) for allowed in allowed_indexes()):
        raise ValueError("Index is outside ELK_INDEX_ALLOWLIST")


def load_profile() -> dict[str, Any]:
    return json.loads(Path(config.RCA_ELK_PROFILE_PATH).read_text(encoding="utf-8"))


def _auth() -> httpx.Auth | None:
    if config.ELK_USERNAME:
        return httpx.BasicAuth(config.ELK_USERNAME, config.ELK_PASSWORD)
    return None


def build_query(
    *,
    profile: dict[str, Any],
    window_from: str,
    window_to: str,
    namespace: str | None,
    pod: str | None,
    app: str | None,
    error_bias: bool,
    size: int,
) -> dict[str, Any]:
    ts_field = profile["timestamp_field"]
    filters: list[dict[str, Any]] = [
        {"range": {ts_field: {"gte": window_from, "lte": window_to}}}
    ]
    for value, field_key in (
        (namespace, "namespace_field"),
        (app, "app_field"),
        (pod, "pod_field"),
    ):
        if value:
            filters.append({"term": {profile[field_key]: value}})
    query: dict[str, Any] = {"bool": {"filter": filters}}
    if error_bias:
        message_fields = profile.get("message_fields") or ["message"]
        should = [
            {
                "query_string": {
                    "fields": message_fields,
                    "query": "ERROR OR FATAL OR Exception OR OutOfMemoryError",
                }
            }
        ]
        query["bool"]["should"] = should
        query["bool"]["minimum_should_match"] = 0
    return {
        "size": size,
        "sort": [{ts_field: "asc"}],
        "track_total_hits": True,
        "_source": profile.get("source_fields") or True,
        "query": query,
    }


def search(*, index: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
    validate_index(index)
    if not config.ELK_URL:
        raise RuntimeError("ELK_URL is not configured")
    headers = {"Authorization": f"ApiKey {config.ELK_API_KEY}"} if config.ELK_API_KEY else {}
    with httpx.Client(
        timeout=timeout,
        verify=config.ELK_VERIFY_SSL,
        auth=_auth(),
        headers=headers,
    ) as client:
        response = client.post(
            f"{config.ELK_URL.rstrip('/')}/{index}/_search",
            json=body,
        )
        response.raise_for_status()
        return response.json()


def normalize_hit(hit: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    src = hit.get("_source") or {}
    message: Any = src.get("message", "")
    if isinstance(message, str) and message.lstrip().startswith("{"):
        try:
            parsed = json.loads(message)
            message = parsed.get("message", message)
        except json.JSONDecodeError:
            pass
    ts_field = profile.get("timestamp_field") or "@timestamp"
    return {
        "ts": src.get(ts_field) or src.get("@timestamp") or "",
        "pod": src.get("pod"),
        "message": str(message),
        "source": src.get("stream") or src.get("container"),
    }


def kibana_url(index: str, window_from: str, window_to: str) -> str | None:
    if not config.ELK_KIBANA_URL:
        return None
    query = quote(f"index={index}&from={window_from}&to={window_to}")
    return (
        f"{config.ELK_KIBANA_URL.rstrip('/')}/app/dashboards#/view/rca-demo-dashboard"
        f"?rca={query}"
    )


def search_logs(
    *,
    index: str,
    from_ts: str,
    to_ts: str,
    namespace: str | None,
    app: str | None,
    pod: str | None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    profile = load_profile()
    body = build_query(
        profile=profile,
        window_from=from_ts,
        window_to=to_ts,
        namespace=namespace,
        pod=pod,
        app=app,
        error_bias=True,
        size=config.RCA_MAX_HITS,
    )
    payload = search(index=index, body=body, timeout=float(config.RCA_ELK_TIMEOUT_SEC))
    logs = [normalize_hit(h, profile) for h in (payload.get("hits") or {}).get("hits") or []]
    total = (payload.get("hits") or {}).get("total", 0)
    if isinstance(total, dict):
        total = total.get("value", 0)
    return logs, {"index": index, "hit_count": int(total or 0), "error": None}
