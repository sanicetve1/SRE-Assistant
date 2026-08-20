"""In-process memory of prior app scan fingerprints for What-changed deltas."""

from __future__ import annotations

import threading
from typing import Any

_lock = threading.Lock()
# key: "namespace/app" → fingerprint from last completed scan
_snapshots: dict[str, dict[str, Any]] = {}


def _key(namespace: str, app: str) -> str:
    return f"{namespace}/{app}"


def fingerprint_app(app: dict[str, Any]) -> dict[str, Any]:
    """Extract comparable fields from an AppFlow report dict."""
    cc = app.get("change_context") or {}
    if hasattr(cc, "model_dump"):
        cc = cc.model_dump()
    diag = app.get("diagnosis") or {}
    if hasattr(diag, "model_dump"):
        diag = diag.model_dump()
    return {
        "overall_status": app.get("overall_status"),
        "root_cause": diag.get("root_cause") if isinstance(diag, dict) else None,
        "image": cc.get("image") if isinstance(cc, dict) else None,
        "replicas_desired": cc.get("replicas_desired") if isinstance(cc, dict) else None,
        "replicas_ready": cc.get("replicas_ready") if isinstance(cc, dict) else None,
        "image_digest": cc.get("image_digest") if isinstance(cc, dict) else None,
    }


def get_previous(namespace: str, app: str) -> dict[str, Any] | None:
    with _lock:
        snap = _snapshots.get(_key(namespace, app))
        return dict(snap) if snap else None


def remember_app(namespace: str, app: str, fingerprint: dict[str, Any]) -> None:
    with _lock:
        _snapshots[_key(namespace, app)] = dict(fingerprint)


def remember_report(report: dict[str, Any] | None) -> None:
    """Store fingerprints for all apps in a finished report."""
    if not report or not isinstance(report.get("apps"), list):
        return
    for item in report["apps"]:
        if not isinstance(item, dict):
            continue
        ns = str(item.get("namespace") or "")
        name = str(item.get("app") or "")
        if not ns or not name:
            continue
        remember_app(ns, name, fingerprint_app(item))


def clear() -> None:
    with _lock:
        _snapshots.clear()
