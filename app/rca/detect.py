"""Extract container observations and classify kube-driven incidents."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Any

from app.rca import store

logger = logging.getLogger(__name__)

_OOM = {"OOMKilled", "oomkilled"}
_CRASH = {"Error", "CrashLoopBackOff", "Completed"}
_EVICT = {"Evicted", "Preempting"}


def _meta(pod: dict) -> dict:
    return pod.get("metadata") or {}


def _status(pod: dict) -> dict:
    return pod.get("status") or {}


def _get(d: dict, *keys: str, default: Any = None) -> Any:
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return default


def _container_statuses(pod: dict) -> list[dict]:
    st = _status(pod)
    return list(st.get("containerStatuses") or st.get("container_statuses") or [])


def _owner(pod: dict) -> tuple[str | None, str | None]:
    refs = _meta(pod).get("ownerReferences") or _meta(pod).get("owner_references") or []
    if not refs:
        return None, None
    ref = refs[0]
    return ref.get("kind"), ref.get("name")


def _app_name(pod: dict, deployments: dict[str, dict] | None = None) -> str:
    labels = _meta(pod).get("labels") or {}
    for key in ("app", "app.kubernetes.io/name", "k8s-app"):
        if labels.get(key):
            return str(labels[key])
    kind, name = _owner(pod)
    if kind == "ReplicaSet" and name and deployments:
        prefix = name.rsplit("-", 1)[0]
        if prefix in deployments:
            return prefix
        return prefix
    return str(_meta(pod).get("name") or "unknown")


def _terminated(cs: dict) -> dict:
    last = cs.get("lastState") or cs.get("last_state") or {}
    term = last.get("terminated") or {}
    if term:
        return term
    state = cs.get("state") or {}
    return state.get("terminated") or {}


def extract_observations(
    namespace: str,
    pods: list[dict],
    *,
    deployments: dict[str, dict] | None = None,
    observed_at: str | None = None,
) -> list[dict[str, Any]]:
    ts = observed_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows: list[dict[str, Any]] = []
    for pod in pods or []:
        meta = _meta(pod)
        uid = meta.get("uid")
        if not uid:
            continue
        kind, owner_name = _owner(pod)
        revision = None
        if deployments and owner_name:
            prefix = owner_name.rsplit("-", 1)[0]
            dep = deployments.get(prefix)
            if dep:
                revision = str(
                    (dep.get("metadata") or {}).get("generation")
                    or (dep.get("status") or {}).get("observedGeneration")
                    or ""
                )
        app = _app_name(pod, deployments)
        phase = _status(pod).get("phase")
        statuses = _container_statuses(pod)
        if not statuses:
            rows.append(
                {
                    "namespace": namespace,
                    "pod_uid": uid,
                    "container_name": "_pod",
                    "pod_name": meta.get("name"),
                    "app": app,
                    "workload_kind": kind,
                    "workload_name": owner_name,
                    "restart_count": 0,
                    "term_reason": None,
                    "term_exit": None,
                    "term_finished_at": None,
                    "phase": phase,
                    "owner_revision": revision,
                    "observed_at": ts,
                }
            )
            continue
        for cs in statuses:
            term = _terminated(cs)
            rows.append(
                {
                    "namespace": namespace,
                    "pod_uid": uid,
                    "container_name": cs.get("name") or "container",
                    "pod_name": meta.get("name"),
                    "app": app,
                    "workload_kind": kind,
                    "workload_name": owner_name,
                    "restart_count": int(
                        _get(cs, "restartCount", "restart_count", default=0) or 0
                    ),
                    "term_reason": term.get("reason"),
                    "term_exit": _get(term, "exitCode", "exit_code"),
                    "term_finished_at": _get(term, "finishedAt", "finished_at"),
                    "phase": phase,
                    "owner_revision": revision,
                    "observed_at": ts,
                }
            )
    return rows


def kube_reason_from_term(reason: str | None, exit_code: Any) -> str:
    r = (reason or "").strip()
    if r in _OOM or exit_code == 137:
        return "oom_killed"
    if r in _EVICT or (r or "").lower() == "evicted":
        return "evicted"
    if r in _CRASH or exit_code not in (None, 0):
        return "crash"
    if "unhealthy" in (r or "").lower() or "kill" in (r or "").lower():
        return "probe_kill"
    return "unknown"


def event_key(
    namespace: str,
    pod_uid: str,
    container: str,
    restart_count: int,
    finished_at: str | None,
) -> str:
    raw = f"{namespace}|{pod_uid}|{container}|{restart_count}|{finished_at or ''}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _classify(
    *,
    reason: str,
    prev_rev: str | None,
    cur_rev: str | None,
) -> tuple[str, bool]:
    if reason in {"oom_killed", "crash", "probe_kill", "evicted"}:
        return "kube_failure", True
    if prev_rev and cur_rev and prev_rev != cur_rev:
        return "expected_change", False
    return "unattributed_replacement", True


def diff_incidents(
    previous: list[dict[str, Any]],
    current: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    prev_map = {
        (r["namespace"], r["pod_uid"], r["container_name"]): r for r in previous
    }
    cur_map = {
        (r["namespace"], r["pod_uid"], r["container_name"]): r for r in current
    }
    incidents: list[dict[str, Any]] = []

    for key, cur in cur_map.items():
        prev = prev_map.get(key)
        if prev is None:
            reason = kube_reason_from_term(cur.get("term_reason"), cur.get("term_exit"))
            if reason == "unknown":
                continue
            classification, worthy = _classify(
                reason=reason,
                prev_rev=None,
                cur_rev=cur.get("owner_revision"),
            )
            incidents.append(
                _incident_row(
                    cur,
                    classification=classification,
                    kube_reason=reason,
                    rca_worthy=worthy,
                    old_pod=cur.get("pod_name"),
                    old_uid=cur.get("pod_uid"),
                    new_pod=cur.get("pod_name"),
                    new_uid=cur.get("pod_uid"),
                )
            )
            continue
        prev_rc = int(prev.get("restart_count") or 0)
        cur_rc = int(cur.get("restart_count") or 0)
        if cur_rc > prev_rc:
            reason = kube_reason_from_term(cur.get("term_reason"), cur.get("term_exit"))
            classification, worthy = _classify(
                reason=reason,
                prev_rev=prev.get("owner_revision"),
                cur_rev=cur.get("owner_revision"),
            )
            incidents.append(
                _incident_row(
                    cur,
                    classification=classification,
                    kube_reason=reason,
                    rca_worthy=worthy,
                    old_pod=prev.get("pod_name"),
                    old_uid=prev.get("pod_uid"),
                    new_pod=cur.get("pod_name"),
                    new_uid=cur.get("pod_uid"),
                )
            )

    # UID gone: replacement
    cur_by_app: dict[str, list[dict[str, Any]]] = {}
    for row in current:
        cur_by_app.setdefault(f"{row['namespace']}/{row.get('app')}", []).append(row)

    for key, prev in prev_map.items():
        if key in cur_map:
            continue
        app_key = f"{prev['namespace']}/{prev.get('app')}"
        replacements = cur_by_app.get(app_key) or []
        new = replacements[0] if replacements else {}
        reason = kube_reason_from_term(prev.get("term_reason"), prev.get("term_exit"))
        classification, worthy = _classify(
            reason=reason,
            prev_rev=prev.get("owner_revision"),
            cur_rev=new.get("owner_revision"),
        )
        incidents.append(
            _incident_row(
                prev,
                classification=classification,
                kube_reason=reason if reason != "unknown" else "unknown",
                rca_worthy=worthy,
                old_pod=prev.get("pod_name"),
                old_uid=prev.get("pod_uid"),
                new_pod=new.get("pod_name"),
                new_uid=new.get("pod_uid"),
            )
        )
    return incidents


def _incident_row(
    src: dict[str, Any],
    *,
    classification: str,
    kube_reason: str,
    rca_worthy: bool,
    old_pod: str | None,
    old_uid: str | None,
    new_pod: str | None,
    new_uid: str | None,
) -> dict[str, Any]:
    finished = src.get("term_finished_at") or src.get("observed_at")
    return {
        "event_key": event_key(
            src["namespace"],
            str(old_uid or src["pod_uid"]),
            str(src.get("container_name") or "container"),
            int(src.get("restart_count") or 0),
            str(finished) if finished else None,
        ),
        "namespace": src["namespace"],
        "app": src.get("app") or "unknown",
        "classification": classification,
        "kube_reason": kube_reason,
        "rca_worthy": 1 if rca_worthy else 0,
        "old_pod": old_pod,
        "old_pod_uid": old_uid,
        "new_pod": new_pod,
        "new_pod_uid": new_uid,
        "container_name": src.get("container_name"),
        "restart_count": int(src.get("restart_count") or 0),
        "occurred_at": finished or src.get("observed_at"),
    }


def ingest_namespace(
    namespace: str,
    pods: list[dict],
    *,
    deployments: dict[str, dict] | None = None,
) -> list[dict[str, Any]]:
    """Diff current pods vs last snapshot; persist new incidents. Returns new rows."""
    current = extract_observations(namespace, pods, deployments=deployments)
    previous = store.list_observations(namespace)
    created: list[dict[str, Any]] = []
    for inc in diff_incidents(previous, current):
        if store.insert_incident(inc):
            created.append(inc)
    store.upsert_observations(current)
    if created:
        logger.info("rca detect: namespace=%s new_incidents=%s", namespace, len(created))
    return created
