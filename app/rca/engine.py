"""Deterministic investigate loop: kube incident + bounded ELK + catalog."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app import config as app_config
from app.rca import elk_client, store
from app.rca.patterns import load_patterns, match_logs


def _parse_ts(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(timezone.utc)
    text = raw.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _window_for_incident(occurred_at: str | None) -> tuple[str, str]:
    t = _parse_ts(occurred_at)
    before = int(getattr(app_config, "RCA_WINDOW_BEFORE_SEC", 300))
    after = int(getattr(app_config, "RCA_WINDOW_AFTER_SEC", 60))
    return _iso(t - timedelta(seconds=before)), _iso(t + timedelta(seconds=after))


def _clamp_window(window_from: str, window_to: str) -> tuple[str, str]:
    start = _parse_ts(window_from)
    end = _parse_ts(window_to)
    if end < start:
        start, end = end, start
    max_sec = int(getattr(app_config, "RCA_MAX_WINDOW_SEC", 7200))
    if (end - start).total_seconds() > max_sec:
        end = start + timedelta(seconds=max_sec)
    return _iso(start), _iso(end)


def _other_errors(records: list[dict[str, Any]], cited_messages: set[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for rec in records:
        msg = str(rec.get("message") or "")
        if msg in cited_messages:
            continue
        if not any(tok in msg.upper() for tok in ("ERROR", "FATAL", "EXCEPTION")):
            continue
        out.append(
            {
                "ts": rec.get("ts"),
                "pod": rec.get("pod"),
                "message": msg,
                "source": rec.get("source"),
            }
        )
        if len(out) >= 5:
            break
    return out


def _conclusion(
    *,
    kube_reason: str | None,
    matches: list[dict[str, Any]],
    elk_error: str | None,
) -> dict[str, Any]:
    kube = kube_reason if kube_reason and kube_reason != "unknown" else None
    if kube and matches:
        return {
            "status": "supported",
            "kube_failure": kube,
            "primary_finding": matches[0]["id"],
            "summary": f"Confirmed Kubernetes {kube}; correlated log finding {matches[0]['title']}",
            "limitations": [
                "Log matches are correlation in the time window, not proof of the application defect."
            ],
        }
    if kube and elk_error:
        return {
            "status": "inconclusive",
            "kube_failure": kube,
            "primary_finding": None,
            "summary": f"Confirmed Kubernetes {kube}; logs not available ({elk_error})",
            "limitations": [elk_error],
        }
    if kube:
        return {
            "status": "suspected",
            "kube_failure": kube,
            "primary_finding": None,
            "summary": f"Confirmed Kubernetes {kube}; no catalog match in the log sample",
            "limitations": ["No catalog pattern matched cited lines."],
        }
    if matches:
        return {
            "status": "suspected",
            "kube_failure": None,
            "primary_finding": matches[0]["id"],
            "summary": f"Log finding {matches[0]['title']} without a Kubernetes failure reason",
            "limitations": ["No kube termination reason on the incident."],
        }
    return {
        "status": "inconclusive",
        "kube_failure": None,
        "primary_finding": None,
        "summary": "No Kubernetes failure reason and no catalog log match",
        "limitations": [elk_error] if elk_error else ["Insufficient evidence."],
    }


def _fetch_records(
    *,
    index: str,
    window_from: str,
    window_to: str,
    namespace: str | None,
    pod: str | None,
    app: str | None,
    steps: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], int, str | None]:
    profile = elk_client.load_profile()
    size = int(getattr(app_config, "RCA_MAX_HITS", 300))
    timeout = float(getattr(app_config, "RCA_ELK_TIMEOUT_SEC", 10))
    last_error: str | None = None
    total = 0
    for attempt, error_bias in enumerate((True, False), start=1):
        body = elk_client.build_query(
            profile=profile,
            window_from=window_from,
            window_to=window_to,
            namespace=namespace,
            pod=pod,
            app=app,
            error_bias=error_bias,
            size=size,
        )
        try:
            raw = elk_client.search(index=index, body=body, timeout=timeout)
        except Exception as exc:
            last_error = str(exc)
            steps.append(
                {"tool": "search_elk", "observation": f"search {attempt} failed: {last_error}"}
            )
            return [], 0, last_error
        hits = (raw.get("hits") or {}).get("hits") or []
        total_raw = (raw.get("hits") or {}).get("total")
        if isinstance(total_raw, dict):
            total = int(total_raw.get("value") or len(hits))
        else:
            total = int(total_raw or len(hits))
        records = [elk_client.normalize_hit(h, profile) for h in hits]
        steps.append(
            {
                "tool": "search_elk",
                "observation": f"search {attempt} bias={error_bias} hits={len(records)} total={total}",
            }
        )
        if records or attempt == 2:
            return records, total, None
    return [], total, last_error


def run_rca(
    *,
    incident_id: str | None = None,
    namespace: str | None = None,
    app: str | None = None,
    index: str | None = None,
    window_from: str | None = None,
    window_to: str | None = None,
    pod: str | None = None,
) -> dict[str, Any]:
    steps: list[dict[str, str]] = []
    incident = store.get_incident(incident_id) if incident_id else None
    if incident_id and incident is None:
        raise KeyError(f"incident not found: {incident_id}")

    kube_reason = incident.get("kube_reason") if incident else None
    ns = (incident or {}).get("namespace") or namespace
    app_name = (incident or {}).get("app") or app
    pod_name = pod or (incident or {}).get("old_pod") or (incident or {}).get("new_pod")

    if incident:
        window_from, window_to = _window_for_incident(incident.get("occurred_at"))
        steps.append({"tool": "build_window", "observation": f"incident {incident_id} T±window"})
    else:
        if not window_from or not window_to:
            raise ValueError("from and to are required when no incident_id is provided")
        window_from, window_to = _clamp_window(window_from, window_to)
        steps.append({"tool": "build_window", "observation": "ad-hoc from/to (clamped)"})

    index_name = elk_client.resolve_index(index)
    elk_error: str | None = None
    records: list[dict[str, Any]] = []
    hit_count = 0
    if not elk_client.elk_configured():
        elk_error = "ELK_URL is not configured"
        steps.append({"tool": "search_elk", "observation": elk_error})
    else:
        records, hit_count, elk_error = _fetch_records(
            index=index_name,
            window_from=window_from,
            window_to=window_to,
            namespace=ns,
            pod=pod_name,
            app=app_name,
            steps=steps,
        )

    patterns_path = getattr(app_config, "RCA_PATTERNS_PATH", "RCA-engine/catalog/patterns.yaml")
    patterns = load_patterns(patterns_path)
    catalog_hash = hashlib.sha256(Path(patterns_path).read_bytes()).hexdigest()[:12]
    matches, _catalog_other = match_logs(patterns, records) if records else ([], [])
    steps.append(
        {"tool": "match_patterns", "observation": f"{len(matches)} catalog matches, hash={catalog_hash}"}
    )
    cited_msgs = {e.get("message") for m in matches for e in m.get("evidence") or []}
    other = _other_errors(records, cited_msgs)

    conclusion = _conclusion(kube_reason=kube_reason, matches=matches, elk_error=elk_error)
    report_id = uuid.uuid4().hex[:16]
    payload = {
        "report_id": report_id,
        "incident_id": incident_id,
        "verdict": conclusion["summary"],
        "conclusion": conclusion,
        "kube_reason": kube_reason,
        "kube_facts": {
            "app": app_name,
            "namespace": ns,
            "old_pod": (incident or {}).get("old_pod"),
            "new_pod": (incident or {}).get("new_pod"),
            "occurred_at": (incident or {}).get("occurred_at"),
            "classification": (incident or {}).get("classification"),
        }
        if incident or ns
        else None,
        "window": {"from": window_from, "to": window_to},
        "elk": {"index": index_name, "hit_count": hit_count, "error": elk_error},
        "matches": matches,
        "other_errors": other,
        "steps": steps,
        "kibana_url": elk_client.kibana_url(index_name, window_from, window_to),
        "catalog_hash": catalog_hash,
    }
    store.save_report(report_id, incident_id, catalog_hash, payload)
    return payload
