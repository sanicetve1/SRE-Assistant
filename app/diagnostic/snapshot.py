"""Build InvestigationSnapshot from agent state / dashboard seeds (D03+)."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.diagnostic.scope import scope_snapshot
from app.diagnostic.types import (
    EventInfo,
    HopObservation,
    InvestigationSnapshot,
    PodInfo,
    WorkloadInfo,
)

logger = logging.getLogger(__name__)

_ONLY_APP = re.compile(
    r"Investigate ONLY app ['\"]([a-z0-9][a-z0-9-]{1,63})['\"]",
    re.I,
)
_NS = re.compile(r"namespace\s+['\"]?([a-z0-9][a-z0-9-]{1,62})", re.I)
_LABEL_APP = re.compile(r"app=([a-z0-9][a-z0-9-]{1,63})", re.I)
_WORKLOAD_CTX = re.compile(
    r"Workload context:\s*(Deployment|StatefulSet|DeploymentConfig|DaemonSet)"
    r"\s+(\d+)/(\d+)\s+ready",
    re.I,
)
_FAILING_HOPS = re.compile(
    r"Dashboard failing hops:\s*([^.]+)",
    re.I,
)
_HOP_PAIR = re.compile(
    r"(Route|Traffic|Service|Endpoints|Pods|Nodes|Workload|Route traffic)"
    r"=(\w+)",
    re.I,
)

_DASH_HOP_TO_ID = {
    "route": "route",
    "route traffic": "traffic",
    "traffic": "traffic",
    "service": "service",
    "endpoints": "endpoints",
    "pods": "pods",
    "nodes": "nodes",
    "workload": "workload",
}


def build_snapshot_from_state(state: dict[str, Any]) -> InvestigationSnapshot | None:
    """Best-effort Snapshot from question + facts + evidence (+ optional seed)."""
    from app.diagnostic.modes import engine_enabled
    from app.agent.report_format import is_ocp_profile

    if not engine_enabled() or not is_ocp_profile():
        return None
    if state.get("status") == "clarifying":
        return None

    question = state.get("current_question") or ""
    seed = state.get("diagnosis_seed")
    if isinstance(seed, dict) and seed.get("namespace") and seed.get("app"):
        try:
            snap = InvestigationSnapshot.model_validate(seed)
            snap = _merge_evidence_into_snapshot(snap, state)
            return scope_snapshot(snap)
        except Exception:
            logger.exception("diagnosis_seed invalid; falling back to evidence builder")

    app, namespace = _resolve_app_ns(state, question)
    if not app or not namespace:
        return None

    hops = _hops_from_question(question)
    workload = _workload_from_question(question, app)
    pods, events = _pods_events_from_facts_and_evidence(state, app, namespace)
    if not workload:
        workload = _workload_from_pods_hint(state, app)

    snap = InvestigationSnapshot(
        namespace=namespace,
        app=app,
        hops=hops,
        workload=workload,
        pods=pods,
        events=events,
        evidence_refs=[
            str(e.get("tool") or "")
            for e in (state.get("evidence_this_turn") or [])
        ],
    )
    return scope_snapshot(snap)


def build_scan_snapshot(
    *,
    namespace: str,
    app: str,
    hops: Any,
    pods: list[dict] | None = None,
    events: list[dict] | None = None,
    workload_kind: str | None = None,
    workload: dict | None = None,
    platform: Any = None,
    resources: dict[str, Any] | None = None,
) -> InvestigationSnapshot:
    """DD1: Build a *rich* snapshot from scanner-parsed data (direct API).

    Unlike ``snapshot_from_app_flow`` (shallow seed for chat hand-off), this
    populates pod phase/ready/symptoms, workload replicas, and events so the
    deterministic engine can reach a complete verdict at scan time.

    Inputs are the objects the scanner already has in ``_build_app``:
    dashboard hops, the selector-matched pods (raw k8s dicts), app-scoped
    events (raw k8s dicts), and the raw workload dict. Pods are already scoped
    by service selector, so no name-prefix scoping is applied here. Pure: no
    I/O.
    """
    hop_obs: list[HopObservation] = []
    for raw in hops or []:
        obs = _scan_hop_obs(raw)
        if obs is not None:
            hop_obs.append(obs)

    desired, ready = _workload_replicas(workload)
    wl: WorkloadInfo | None = None
    if workload_kind or desired is not None:
        wl = WorkloadInfo(
            kind=workload_kind,
            name=app,
            desired=desired,
            ready=ready,
        )

    pod_infos = [_scan_pod_info(p) for p in (pods or [])]
    event_infos = [_scan_event_info(e) for e in (events or [])]

    plat = None
    if platform is not None:
        from app.diagnostic.types import PlatformSnapshot

        if isinstance(platform, PlatformSnapshot):
            plat = platform
        elif hasattr(platform, "model_dump"):
            plat = PlatformSnapshot.model_validate(platform.model_dump())
        elif isinstance(platform, dict):
            plat = PlatformSnapshot.model_validate(platform)

    return InvestigationSnapshot(
        namespace=namespace,
        app=app,
        hops=hop_obs,
        workload=wl,
        pods=pod_infos,
        events=event_infos,
        platform=plat,
        resources=dict(resources or {}),
        evidence_refs=["scan:dashboard"],
    )


def _scan_hop_obs(raw: Any) -> HopObservation | None:
    if hasattr(raw, "id"):
        hid_raw, status_raw, detail = raw.id, raw.status, getattr(raw, "detail", "")
    elif isinstance(raw, dict):
        hid_raw = raw.get("id") or raw.get("label") or ""
        status_raw = raw.get("status") or "unknown"
        detail = raw.get("detail") or ""
    else:
        return None
    hid = _map_dash_hop_id(str(hid_raw))
    if not hid:
        return None
    return HopObservation(
        hop=hid,  # type: ignore[arg-type]
        status=_map_dash_status(str(status_raw)),  # type: ignore[arg-type]
        detail=str(detail or ""),
    )


def _workload_replicas(workload: dict | None) -> tuple[int | None, int | None]:
    if not workload:
        return None, None
    spec = workload.get("spec") or {}
    status = workload.get("status") or {}
    desired = spec.get("replicas")
    ready = (
        status.get("readyReplicas")
        if status.get("readyReplicas") is not None
        else status.get("ready_replicas")
    )
    return desired, ready


def _scan_pod_ready(pod: dict) -> bool | None:
    for cond in (pod.get("status") or {}).get("conditions") or []:
        if cond.get("type") == "Ready":
            return cond.get("status") == "True"
    return None


def _scan_pod_info(pod: dict) -> PodInfo:
    from app.connection.client import pod_failure_reason
    from app.diagnostic.detectors import extract_container_terminations

    meta = pod.get("metadata") or {}
    name = meta.get("name") or ""
    status = pod.get("status") or {}
    phase = status.get("phase")
    ready = _scan_pod_ready(pod)

    symptoms: list[str] = []
    reason = pod_failure_reason(pod)
    if reason:
        symptoms.append(reason)
    if phase == "Pending" and not symptoms:
        symptoms.append("Pending")

    last_exit: int | None = None
    last_term: str | None = None
    for row in extract_container_terminations([pod]):
        code = row.get("exit_code")
        term = row.get("reason")
        if term == "OOMKilled" and "OOMKilled" not in symptoms:
            symptoms.append("OOMKilled")
        if code == 137 and "OOMKilled" not in symptoms:
            symptoms.append("OOMKilled")
        if last_exit is None and code is not None:
            last_exit = int(code)
            last_term = str(term) if term else None
        if term and last_term is None:
            last_term = str(term)

    return PodInfo(
        name=str(name),
        phase=phase,
        ready=ready,
        symptoms=symptoms,
        last_exit_code=last_exit,
        last_termination_reason=last_term,
    )


def _scan_event_info(event: dict) -> EventInfo:
    involved = event.get("involvedObject") or event.get("involved_object") or {}
    return EventInfo(
        reason=str(event.get("reason") or ""),
        message=str(event.get("message") or ""),
        involved_name=str(involved.get("name") or ""),
        type=str(event.get("type") or ""),
    )


def snapshot_from_app_flow(report: Any) -> InvestigationSnapshot | None:
    """D06: map AppFlowReport (or dict) → Snapshot."""
    if report is None:
        return None
    if hasattr(report, "model_dump"):
        data = report.model_dump()
    elif isinstance(report, dict):
        data = report
    else:
        return None

    app = data.get("app") or ""
    namespace = data.get("namespace") or ""
    if not app or not namespace:
        return None

    hops: list[HopObservation] = []
    for hop in data.get("hops") or []:
        hid = _map_dash_hop_id(str(hop.get("id") or hop.get("label") or ""))
        if not hid:
            continue
        status = _map_dash_status(str(hop.get("status") or "unknown"))
        hops.append(
            HopObservation(
                hop=hid,  # type: ignore[arg-type]
                status=status,  # type: ignore[arg-type]
                detail=str(hop.get("detail") or ""),
            )
        )

    workload = None
    ctx = data.get("change_context") or {}
    if isinstance(ctx, dict) and (
        ctx.get("workload_kind") or ctx.get("replicas_desired") is not None
    ):
        workload = WorkloadInfo(
            kind=ctx.get("workload_kind"),
            name=app,
            desired=ctx.get("replicas_desired"),
            ready=ctx.get("replicas_ready"),
        )

    pods: list[PodInfo] = []
    for name in data.get("pod_names") or []:
        pods.append(PodInfo(name=str(name), phase="Unknown"))

    snap = InvestigationSnapshot(
        namespace=namespace,
        app=app,
        hops=hops,
        workload=workload,
        pods=pods,
        evidence_refs=["seed:dashboard"],
    )
    return scope_snapshot(snap)


def _map_dash_hop_id(raw: str) -> str | None:
    key = raw.strip().lower().replace("_", " ")
    if key in _DASH_HOP_TO_ID:
        return _DASH_HOP_TO_ID[key]
    # ids like "route", "endpoints"
    compact = key.replace(" ", "")
    for hop in (
        "route",
        "traffic",
        "service",
        "endpoints",
        "workload",
        "pods",
        "container",
        "nodes",
    ):
        if compact == hop or compact.startswith(hop):
            return hop
    if "traffic" in key:
        return "traffic"
    return None


def _map_dash_status(status: str) -> str:
    s = status.lower()
    if s in {"pass", "ok", "healthy"}:
        return "ok"
    if s in {"warn", "warning"}:
        return "warn"
    if s in {"fail", "error", "failed"}:
        return "fail"
    if s in {"n/a", "na", "unavailable", "no_access"}:
        return "n/a"
    return "unknown"


def _resolve_app_ns(state: dict, question: str) -> tuple[str, str]:
    app = ""
    for pattern in (_ONLY_APP, _LABEL_APP):
        m = pattern.search(question)
        if m:
            app = m.group(1)
            break
    ns = ""
    m = _NS.search(question)
    if m:
        ns = m.group(1)
    if not ns:
        from app import config as app_config

        if app_config.WATCH_NAMESPACES:
            ns = app_config.WATCH_NAMESPACES[0]
    if not app:
        for entity in state.get("active_subjects") or []:
            if entity.get("type") in {"deployment", "service", "route", "pod"}:
                app = entity.get("name") or ""
                if app and "-" in app and entity.get("type") == "pod":
                    # best-effort strip replica suffix
                    parts = app.rsplit("-", 2)
                    if len(parts) >= 3 and len(parts[-1]) >= 4:
                        app = parts[0]
                break
    return app, ns


def _hops_from_question(question: str) -> list[HopObservation]:
    hops: list[HopObservation] = []
    m = _FAILING_HOPS.search(question)
    blob = m.group(1) if m else question
    for match in _HOP_PAIR.finditer(blob):
        label, status = match.group(1), match.group(2)
        hid = _map_dash_hop_id(label)
        if not hid:
            continue
        hops.append(
            HopObservation(
                hop=hid,  # type: ignore[arg-type]
                status=_map_dash_status(status),  # type: ignore[arg-type]
                detail="",
            )
        )
    return hops


def _workload_from_question(question: str, app: str) -> WorkloadInfo | None:
    m = _WORKLOAD_CTX.search(question)
    if not m:
        return None
    return WorkloadInfo(
        kind=m.group(1),
        name=app,
        ready=int(m.group(2)),
        desired=int(m.group(3)),
    )


def _workload_from_pods_hint(state: dict, app: str) -> WorkloadInfo | None:
    return None


def _pods_events_from_facts_and_evidence(
    state: dict, app: str, namespace: str
) -> tuple[list[PodInfo], list[EventInfo]]:
    pods: dict[str, PodInfo] = {}
    events: list[EventInfo] = []
    prefix = f"{app}-"

    for fact in state.get("facts") or []:
        if fact.get("subject_type") != "pod":
            continue
        subject = fact.get("subject") or ""
        name = subject.split("/", 1)[-1]
        if name != app and not name.startswith(prefix):
            continue
        pod = pods.setdefault(name, PodInfo(name=name))
        if fact.get("key") == "phase":
            pod.phase = fact.get("value")
        if fact.get("key") == "symptom":
            val = fact.get("value") or ""
            if val and val not in pod.symptoms:
                pod.symptoms.append(val)

    # Scan evidence text for common symptoms / empty lists
    for item in state.get("evidence_this_turn") or []:
        out = str(item.get("output") or "")
        err = str(item.get("error") or "")
        blob = f"{out}\n{err}"
        tool = str(item.get("tool") or "")
        if "events" in tool.lower():
            for line in blob.splitlines():
                if app in line or prefix in line:
                    events.append(
                        EventInfo(
                            message=line[:300],
                            involved_name=app,
                            type="Warning" if "Warning" in line else "",
                        )
                    )
        for symptom in (
            "CreateContainerConfigError",
            "ImagePullBackOff",
            "ErrImagePull",
            "CrashLoopBackOff",
            "OOMKilled",
        ):
            if symptom in blob and app in blob:
                # attach to a synthetic pod if needed
                pname = f"{app}-unknown"
                pod = pods.setdefault(pname, PodInfo(name=pname, phase="Unknown"))
                if symptom not in pod.symptoms:
                    pod.symptoms.append(symptom)

    return list(pods.values()), events


def _merge_evidence_into_snapshot(
    snap: InvestigationSnapshot, state: dict
) -> InvestigationSnapshot:
    """Layer live facts/evidence onto a dashboard seed."""
    pods, events = _pods_events_from_facts_and_evidence(
        state, snap.app, snap.namespace
    )
    if pods:
        # Prefer richer symptom pods
        by_name = {p.name: p for p in snap.pods}
        for p in pods:
            prev = by_name.get(p.name)
            if prev is None or (p.symptoms and not prev.symptoms):
                by_name[p.name] = p
        snap.pods = list(by_name.values())
    if events:
        snap.events = list(snap.events) + events
    if snap.workload is None:
        snap.workload = _workload_from_question(
            state.get("current_question") or "", snap.app
        )
    return snap
