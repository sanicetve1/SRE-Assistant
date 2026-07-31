"""Live cluster reads for agentic playbooks (same tool names as MCP allowlist).

Uses the agent's kube client (already authenticated for dashboard scans).
MCP sidecar is optional; when credentials fail there, cluster reads still work.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)


def cluster_call_tool(
    tool: str,
    args: dict,
    *,
    client_factory: Callable[[], Any] | None = None,
) -> Any:
    """Execute an allowlisted read tool via OCPClient. Sync — wrap in asyncio.to_thread."""
    if client_factory is None:
        from app.connection.factory import build_client

        client_factory = build_client
    client = client_factory()
    ns = str(args.get("namespace") or "")
    name = str(args.get("name") or "")

    if tool in {"pods_list", "pods_list_in_namespace"}:
        items = client.list_pods(ns)
        return {
            "apiVersion": "v1",
            "kind": "List",
            "namespace": ns,
            "items": items,
            "summary": f"{len(items)} pod(s) in '{ns}'",
        }

    if tool == "pods_get":
        return client.get_pod(ns, name)

    if tool == "pods_log":
        container = args.get("container")
        # Prefer previous container logs for CrashLoop; fall back to current.
        try:
            text = client.read_pod_logs(
                ns, name, container=container, tail_lines=100, previous=True
            )
            if text.strip():
                return text
        except Exception as exc:
            logger.debug("previous logs unavailable for %s: %s", name, exc)
        return client.read_pod_logs(
            ns, name, container=container, tail_lines=100, previous=False
        )

    if tool == "events_list":
        items = client.list_events(ns)
        # Prefer Warning events; keep short list for summarizer.
        warnings = [
            e
            for e in items
            if str(e.get("type") or e.get("Type") or "").lower() == "warning"
        ]
        chosen = warnings[:20] if warnings else items[:20]
        return {
            "apiVersion": "v1",
            "kind": "List",
            "items": chosen,
            "summary": f"{len(chosen)} event(s) in '{ns}'",
        }

    if tool == "resources_list":
        kind = str(args.get("kind") or "")
        items = _list_kind(client, ns, kind)
        return {
            "apiVersion": str(args.get("apiVersion") or "v1"),
            "kind": "List",
            "items": items,
            "summary": f"{len(items)} {kind}(s) in '{ns}'",
        }

    if tool == "resources_get":
        kind = str(args.get("kind") or "")
        return _get_kind(client, ns, kind, name)

    raise RuntimeError(f"unsupported cluster read tool: {tool}")


def _list_kind(client: Any, namespace: str, kind: str) -> list[dict]:
    k = kind.lower()
    if k == "pod":
        return client.list_pods(namespace)
    if k == "service":
        return client.list_services(namespace)
    if k == "endpoints":
        return client.list_endpoints(namespace)
    if k == "deployment":
        return client.list_deployments(namespace)
    if k == "secret":
        # Metadata-oriented: strip data values for safety.
        out = []
        for s in client.list_secrets(namespace):
            meta = dict(s.get("metadata") or {})
            out.append(
                {
                    "apiVersion": "v1",
                    "kind": "Secret",
                    "metadata": {
                        "name": meta.get("name"),
                        "namespace": meta.get("namespace"),
                        "labels": meta.get("labels") or {},
                    },
                    "type": s.get("type"),
                }
            )
        return out
    if k == "configmap":
        return client.list_config_maps(namespace)
    raise RuntimeError(f"unsupported resources_list kind: {kind}")


def _get_kind(client: Any, namespace: str, kind: str, name: str) -> dict:
    k = kind.lower()
    if k == "pod":
        return client.get_pod(namespace, name)
    items: list[dict]
    if k == "service":
        items = client.list_services(namespace)
    elif k == "endpoints":
        items = client.list_endpoints(namespace)
    elif k == "deployment":
        items = client.list_deployments(namespace)
    elif k == "secret":
        items = _list_kind(client, namespace, "Secret")
    else:
        raise RuntimeError(f"unsupported resources_get kind: {kind}")
    for it in items:
        if str((it.get("metadata") or {}).get("name") or "") == name:
            return it
    raise RuntimeError(f"{kind}/{name} not found in {namespace}")
