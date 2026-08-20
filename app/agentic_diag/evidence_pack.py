"""Build a rich evidence pack from existing app-card payload for the reasoner.

Deterministic diagnosis + triage + hops remain the source of truth; the LLM
only synthesizes over this pack.
"""

from __future__ import annotations

import re
from typing import Any


def build_evidence_pack(payload: dict[str, Any], *, shared: dict | None = None) -> dict[str, Any]:
    """Assemble structured facts already computed on the app card."""
    hops = payload.get("hops") or []
    diagnosis = payload.get("diagnosis") or {}
    enrichment = payload.get("enrichment") or {}
    triage = enrichment.get("startup_triage") or {}
    rollout = enrichment.get("rollout")
    events = enrichment.get("events") or []
    pods = enrichment.get("pods") or []

    failing_hops = [_hop_summary(h) for h in hops if h.get("status") in {"fail", "warn", "degraded"}]
    pass_hops = [_hop_summary(h) for h in hops if h.get("status") == "pass"]

    warning_events = [
        {
            "reason": e.get("reason"),
            "message": str(e.get("message") or "")[:220],
            "involved": e.get("involved"),
        }
        for e in events
        if str(e.get("type") or "") == "Warning"
        and _is_actionable_warning(e)
    ][:8]

    stack_snippets = [
        s
        for s in (triage.get("log_snippets") or [])
        if re.search(r"(exception|traceback|fatal|oom|panic|stderr)", str(s), re.I)
    ][:3]

    operator_actions = list(diagnosis.get("operator_actions") or [])
    change = payload.get("change_context") or {}
    if not isinstance(change, dict):
        change = {}
    change_block = {
        "image": change.get("image"),
        "digest": change.get("image_digest") or change.get("digest"),
        "previous_image": change.get("previous_image"),
        "image_changed": bool(change.get("image_changed")),
        "change_cause": change.get("change_cause"),
        "rollout_revision": change.get("rollout_revision"),
        "last_rollout_at": change.get("last_rollout_at"),
        "restarted_at": change.get("restarted_at"),
        "failing_since": change.get("failing_since"),
        "recent_change": bool(change.get("recent_change")),
        "gitops_source": change.get("gitops_source"),
    }
    # Drop empty change block so packs stay small when nothing known.
    if not any(v not in (None, False, "") for v in change_block.values()):
        change_block = {}

    gaps = _gaps(
        diagnosis=diagnosis,
        rollout=rollout,
        triage=triage,
        failing_hops=failing_hops,
        pods=pods,
    )

    return {
        "app": {
            "name": payload.get("app"),
            "namespace": payload.get("namespace"),
            "overall_status": payload.get("overall_status"),
        },
        "diagnosis": {
            "root_cause": diagnosis.get("root_cause"),
            "confidence": diagnosis.get("confidence"),
            "status": diagnosis.get("status"),
            "summary": diagnosis.get("summary") or diagnosis.get("llm_summary"),
            "evidence": (diagnosis.get("evidence") or [])[:8],
            "operator_actions": operator_actions[:5],
        },
        "failing_hops": failing_hops,
        "pass_hops": pass_hops[:6],
        "startup_triage": {
            "top_reason": triage.get("top_reason"),
            "findings": (triage.get("findings") or [])[:5],
            "log_snippets": (triage.get("log_snippets") or [])[:3],
            "stack_snippets": stack_snippets,
            "note": triage.get("note"),
        },
        "warning_events": warning_events,
        "rollout": rollout,
        "change": change_block,
        "pods_summary": [
            {
                "name": p.get("name"),
                "phase": p.get("phase"),
                "ready": p.get("ready"),
                "restarts": p.get("restarts"),
                "reason": p.get("reason") or p.get("waiting_reason"),
            }
            for p in pods[:8]
        ],
        "shared": shared or {},
        "gaps": gaps,
    }


def _is_actionable_warning(event: dict[str, Any]) -> bool:
    blob = f"{event.get('reason') or ''} {event.get('message') or ''}".lower()
    keywords = (
        "failed",
        "backoff",
        "unhealthy",
        "probe",
        "oom",
        "kill",
        "quota",
        "exceeded",
        "unschedulable",
        "mount",
        "pull",
        "crash",
        "error",
    )
    return any(k in blob for k in keywords)


def _hop_summary(hop: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": hop.get("id"),
        "label": hop.get("label"),
        "status": hop.get("status"),
        "detail": hop.get("detail"),
        "evidence": hop.get("evidence") or hop.get("checks") or [],
    }


def _gaps(
    *,
    diagnosis: dict,
    rollout: Any,
    triage: dict,
    failing_hops: list,
    pods: list,
) -> list[str]:
    gaps: list[str] = []
    if not diagnosis.get("root_cause"):
        gaps.append("diagnosis.root_cause missing")
    if not diagnosis.get("operator_actions"):
        gaps.append("diagnosis.operator_actions missing")
    if not rollout:
        gaps.append("enrichment.rollout missing")
    elif isinstance(rollout, dict) and rollout.get("desired") is None:
        gaps.append("rollout.desired unknown")
    if not (triage.get("findings") or []):
        gaps.append("startup_triage.findings empty")
    if not failing_hops:
        gaps.append("no failing hops recorded")
    if not pods:
        gaps.append("enrichment.pods empty")
    return gaps
