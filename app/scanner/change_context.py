"""Phase 14 — build workload change context and failing-since heuristics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.connection.client import pod_failure_reason
from app.schemas.change_context import ChangeContext

_GITOPS_ANNOTATIONS = (
    ("argocd.argoproj.io/tracking-id", "Argo CD"),
    ("argocd.argoproj.io/app-name", "Argo CD"),
    ("kustomize.toolkit.fluxcd.io/name", "Flux"),
    ("helm.toolkit.fluxcd.io/name", "Flux"),
)


def build_change_context(
    *,
    workload_kind: str | None,
    workload: dict | None,
    pods: list[dict],
    events: list[dict],
    app_failing: bool,
) -> ChangeContext | None:
    if workload is None and not pods:
        return None

    ctx = ChangeContext(workload_kind=workload_kind)
    if workload:
        _fill_workload(ctx, workload)
    ctx.restarted_at = _restarted_at(pods)
    if app_failing:
        ctx.failing_since = _failing_since(pods, events)
    ctx.recent_change = _is_recent_change(ctx, within_hours=24)

    if not any(
        [
            ctx.replicas_desired is not None,
            ctx.image,
            ctx.change_cause,
            ctx.last_rollout_at,
            ctx.failing_since,
            ctx.restarted_at,
            ctx.gitops_source,
            ctx.image_changed,
        ]
    ):
        return None
    return ctx


def _fill_workload(ctx: ChangeContext, workload: dict) -> None:
    meta = workload.get("metadata", {})
    spec = workload.get("spec", {})
    status = workload.get("status", {})
    annotations = meta.get("annotations") or {}

    ctx.replicas_desired = spec.get("replicas")
    ctx.replicas_ready = status.get("readyReplicas") or status.get("ready_replicas") or 0
    ctx.rollout_revision = status.get("observedGeneration") or meta.get("generation")
    ctx.change_cause = annotations.get("kubernetes.io/change-cause")
    ctx.gitops_source = _gitops_source(annotations)

    template = spec.get("template", {})
    containers = template.get("spec", {}).get("containers") or []
    if containers:
        ctx.image = containers[0].get("image")

    prev = annotations.get("ocp-agent.io/previous-image") or annotations.get(
        "kubectl.kubernetes.io/last-applied-image"
    )
    if not prev:
        # ReplicaSet-style image change hint from annotation when present.
        prev = annotations.get("image.openshift.io/triggers-previous")
    if prev and ctx.image and prev != ctx.image:
        ctx.previous_image = prev
        ctx.image_changed = True

    for cond in status.get("conditions") or []:
        if cond.get("type") == "Progressing":
            ts = cond.get("lastUpdateTime") or cond.get("last_update_time")
            if ts:
                ctx.last_rollout_at = _human_age(ts)
            break

    if not ctx.last_rollout_at:
        created = meta.get("creationTimestamp") or meta.get("creation_timestamp")
        if created:
            ctx.last_rollout_at = _human_age(created)


def _gitops_source(annotations: dict) -> str | None:
    for key, label in _GITOPS_ANNOTATIONS:
        if annotations.get(key):
            return label
    return None


def _restarted_at(pods: list[dict]) -> str | None:
    newest: datetime | None = None
    for pod in pods or []:
        for cs in (pod.get("status") or {}).get("containerStatuses") or []:
            state = cs.get("state") or {}
            running = state.get("running") or {}
            ts = _parse_ts(running.get("startedAt") or running.get("started_at") or "")
            if ts and (newest is None or ts > newest):
                newest = ts
    if newest is None:
        return None
    return _human_age(newest.isoformat().replace("+00:00", "Z"))


def _is_recent_change(ctx: ChangeContext, *, within_hours: int) -> bool:
    if ctx.image_changed:
        return True
    for raw in (ctx.last_rollout_at, ctx.restarted_at):
        # Human ages like "3h ago" / "20m ago" / "just now"
        if not raw:
            continue
        if raw == "just now":
            return True
        if raw.endswith("m ago"):
            try:
                return int(raw.replace("m ago", "")) < within_hours * 60
            except ValueError:
                continue
        if raw.endswith("h ago"):
            try:
                return int(raw.replace("h ago", "")) < within_hours
            except ValueError:
                continue
    return False


def _failing_since(pods: list[dict], events: list[dict]) -> str | None:
    oldest: datetime | None = None

    for pod in pods:
        if _pod_is_healthy(pod):
            continue
        ts = _pod_failure_time(pod)
        if ts and (oldest is None or ts < oldest):
            oldest = ts

    for event in events:
        if event.get("type") != "Warning":
            continue
        ts = _parse_ts(event.get("lastTimestamp") or event.get("firstTimestamp") or "")
        if ts and (oldest is None or ts < oldest):
            oldest = ts

    if oldest is None:
        return None
    return f"since {_human_age(oldest.isoformat().replace('+00:00', 'Z'))}"


def _pod_is_healthy(pod: dict) -> bool:
    if pod_failure_reason(pod):
        return False
    phase = pod.get("status", {}).get("phase", "")
    return phase in {"Running", "Succeeded", "Completed"}


def _pod_failure_time(pod: dict) -> datetime | None:
    for cond in pod.get("status", {}).get("conditions") or []:
        if cond.get("type") == "Ready" and cond.get("status") == "False":
            ts = _parse_ts(cond.get("lastTransitionTime") or "")
            if ts:
                return ts
    for cs in pod.get("status", {}).get("containerStatuses") or pod.get("status", {}).get("container_statuses") or []:
        state = cs.get("state") or {}
        for phase in ("waiting", "terminated"):
            block = state.get(phase) or {}
            ts = _parse_ts(block.get("startedAt") or block.get("finishedAt") or "")
            if ts:
                return ts
    return _parse_ts(pod.get("metadata", {}).get("creationTimestamp") or "")


def _parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str):
        value = str(value)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _human_age(ts: Any) -> str:
    parsed = _parse_ts(ts)
    if not parsed:
        if isinstance(ts, str):
            return ts[:16]
        return "unknown"
    now = datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    delta = now - parsed
    minutes = int(delta.total_seconds() // 60)
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes}m ago"
    hours = minutes // 60
    if hours < 48:
        return f"{hours}h ago"
    days = hours // 24
    return f"{days}d ago"
