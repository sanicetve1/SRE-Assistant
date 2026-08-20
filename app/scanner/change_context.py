"""Phase 14 / SA1 — build workload change context and failing-since heuristics."""

from __future__ import annotations

from datetime import datetime, timezone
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
    replica_sets: list[dict] | None = None,
    previous_scan: dict[str, Any] | None = None,
) -> ChangeContext | None:
    if workload is None and not pods:
        return None

    ctx = ChangeContext(workload_kind=workload_kind)
    if workload:
        _fill_workload(ctx, workload)
    ctx.restarted_at = _restarted_at(pods)
    # SA1: prefer running/terminated pod imageID digest when flag on (default on).
    if _digest_enabled():
        digest = _image_digest_from_pods(pods)
        if digest:
            ctx.image_digest = digest

    if replica_sets and workload and _what_changed_enabled():
        _apply_replica_set_history(ctx, workload, replica_sets)

    if app_failing:
        ctx.failing_since = _failing_since(pods, events)

    if previous_scan and _what_changed_enabled():
        _apply_scan_delta(ctx, previous_scan)

    ctx.change_lines = _build_change_lines(ctx)
    ctx.recent_change = _is_recent_change(ctx, within_hours=24) or bool(ctx.change_lines)

    if not any(
        [
            ctx.replicas_desired is not None,
            ctx.image,
            ctx.image_digest,
            ctx.change_cause,
            ctx.last_rollout_at,
            ctx.failing_since,
            ctx.restarted_at,
            ctx.gitops_source,
            ctx.image_changed,
            ctx.change_lines,
            ctx.previous_overall_status,
            ctx.previous_root_cause,
        ]
    ):
        return None
    return ctx


def _digest_enabled() -> bool:
    try:
        from app import config as app_config

        return bool(getattr(app_config, "DASHBOARD_CHANGE_DIGEST", True))
    except Exception:
        return True


def _what_changed_enabled() -> bool:
    try:
        from app import config as app_config

        return bool(getattr(app_config, "DASHBOARD_WHAT_CHANGED", True))
    except Exception:
        return True


def _image_digest_from_pods(pods: list[dict]) -> str | None:
    """Extract sha256 digest from containerStatuses[].imageID."""
    for pod in pods or []:
        for cs in (pod.get("status") or {}).get("containerStatuses") or []:
            image_id = cs.get("imageID") or cs.get("image_id") or ""
            dig = _parse_image_id_digest(str(image_id))
            if dig:
                return dig
        for cs in (pod.get("status") or {}).get("initContainerStatuses") or []:
            image_id = cs.get("imageID") or cs.get("image_id") or ""
            dig = _parse_image_id_digest(str(image_id))
            if dig:
                return dig
    return None


def _parse_image_id_digest(image_id: str) -> str | None:
    if not image_id:
        return None
    # e.g. docker-pullable://registry/...@sha256:abcd...
    if "@sha256:" in image_id:
        return "sha256:" + image_id.split("@sha256:", 1)[1].strip()
    if image_id.startswith("sha256:"):
        return image_id.strip()
    return None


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


def _apply_replica_set_history(
    ctx: ChangeContext, workload: dict, replica_sets: list[dict]
) -> None:
    """Set previous_image from an older ReplicaSet owned by this Deployment."""
    if ctx.image_changed and ctx.previous_image:
        return
    meta = workload.get("metadata") or {}
    uid = meta.get("uid")
    name = meta.get("name")
    if not name:
        return

    owned: list[tuple[datetime, str, dict]] = []
    for rs in replica_sets or []:
        rs_meta = rs.get("metadata") or {}
        if not _owned_by_deployment(rs_meta, uid=uid, name=name):
            continue
        img = _template_image(rs)
        if not img:
            continue
        created = _parse_ts(rs_meta.get("creationTimestamp") or rs_meta.get("creation_timestamp"))
        owned.append((created or datetime.min.replace(tzinfo=timezone.utc), img, rs))

    if len(owned) < 2:
        return
    owned.sort(key=lambda t: t[0], reverse=True)
    current = ctx.image
    for _ts, img, _rs in owned:
        if current and img != current:
            ctx.previous_image = img
            ctx.image_changed = True
            return
        if not current:
            # First distinct pair
            continue
    # If newest RS image differs from deploy template, still try second
    if owned[0][1] != owned[1][1]:
        ctx.previous_image = owned[1][1]
        if not ctx.image:
            ctx.image = owned[0][1]
        ctx.image_changed = True


def _owned_by_deployment(rs_meta: dict, *, uid: str | None, name: str) -> bool:
    for ref in rs_meta.get("ownerReferences") or rs_meta.get("owner_references") or []:
        kind = (ref.get("kind") or "").lower()
        if kind != "deployment":
            continue
        if uid and ref.get("uid") == uid:
            return True
        if ref.get("name") == name:
            return True
    # Fallback: RS name prefix deploy-
    rs_name = rs_meta.get("name") or ""
    return bool(name and rs_name.startswith(f"{name}-"))


def _template_image(obj: dict) -> str | None:
    containers = (
        ((obj.get("spec") or {}).get("template") or {}).get("spec") or {}
    ).get("containers") or []
    if not containers:
        return None
    return containers[0].get("image")


def _apply_scan_delta(ctx: ChangeContext, previous: dict[str, Any]) -> None:
    """Compare against prior scan fingerprint (status / replicas / image).

    Root-cause delta is applied later once diagnosis is known
    (``apply_diagnosis_change_delta``).
    """
    prev_status = previous.get("overall_status")
    prev_image = previous.get("image")
    prev_desired = previous.get("replicas_desired")

    if prev_status:
        ctx.previous_overall_status = str(prev_status)
    if prev_desired is not None:
        ctx.previous_replicas_desired = prev_desired

    if (
        prev_image
        and ctx.image
        and prev_image != ctx.image
        and not ctx.image_changed
    ):
        ctx.previous_image = prev_image
        ctx.image_changed = True


def apply_diagnosis_change_delta(
    ctx: ChangeContext | None,
    *,
    previous_scan: dict[str, Any] | None,
    diagnosis: dict[str, Any] | None,
    overall_status: str | None = None,
) -> ChangeContext | None:
    """Attach cause/status deltas after diagnosis is available; refresh change_lines."""
    if ctx is None or not previous_scan:
        return ctx
    prev_cause = previous_scan.get("root_cause")
    cur_cause = None
    if isinstance(diagnosis, dict):
        cur_cause = diagnosis.get("root_cause")
    if prev_cause and cur_cause and prev_cause != cur_cause:
        ctx.previous_root_cause = str(prev_cause)
    else:
        ctx.previous_root_cause = None

    prev_status = previous_scan.get("overall_status")
    if (
        prev_status
        and overall_status
        and prev_status != overall_status
    ):
        ctx.previous_overall_status = str(prev_status)
    elif prev_status == overall_status:
        # No status transition — drop for cleaner UI unless other deltas exist
        if not ctx.image_changed and (
            ctx.previous_replicas_desired is None
            or ctx.previous_replicas_desired == ctx.replicas_desired
        ):
            ctx.previous_overall_status = None

    ctx.change_lines = _build_change_lines(ctx)
    ctx.recent_change = _is_recent_change(ctx, within_hours=24) or bool(ctx.change_lines)
    return ctx


def _build_change_lines(ctx: ChangeContext) -> list[str]:
    lines: list[str] = []
    if ctx.image_changed and ctx.previous_image and ctx.image:
        lines.append(
            f"Image: was {ChangeContext._short_image(ctx.previous_image)} "
            f"→ now {ChangeContext._short_image(ctx.image)}"
        )
    elif ctx.image_changed and ctx.previous_image:
        lines.append(f"Image: was {ChangeContext._short_image(ctx.previous_image)}")

    if (
        ctx.previous_replicas_desired is not None
        and ctx.replicas_desired is not None
        and ctx.previous_replicas_desired != ctx.replicas_desired
    ):
        lines.append(
            f"Replicas desired: {ctx.previous_replicas_desired} → {ctx.replicas_desired}"
        )

    if (
        ctx.previous_overall_status
        and ctx.previous_overall_status == "pass"
    ):
        lines.append("Status: was healthy → now failing")
    elif ctx.previous_overall_status and ctx.previous_overall_status not in {
        "fail",
        "warn",
        "degraded",
    }:
        lines.append(f"Status: was {ctx.previous_overall_status} → now failing")

    if ctx.previous_root_cause:
        lines.append(f"Cause was: {ctx.previous_root_cause.replace('_', ' ')}")

    if ctx.failing_since:
        lines.append(f"Failing {ctx.failing_since}")
    elif ctx.last_rollout_at and (
        ctx.image_changed or ctx.previous_overall_status or ctx.previous_root_cause
    ):
        lines.append(f"Rollout {ctx.last_rollout_at}")

    if ctx.change_cause and ctx.change_cause not in " ".join(lines):
        lines.append(f"Change-cause: {ctx.change_cause[:100]}")

    # Deduplicate while preserving order
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        if line not in seen:
            seen.add(line)
            out.append(line)
    return out[:6]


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
    if ctx.previous_overall_status == "pass":
        return True
    if (
        ctx.previous_replicas_desired is not None
        and ctx.replicas_desired is not None
        and ctx.previous_replicas_desired != ctx.replicas_desired
    ):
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
    phase = (pod.get("status") or {}).get("phase", "")
    if phase in {"Succeeded", "Completed"}:
        return True
    if phase != "Running":
        return False
    for cond in (pod.get("status") or {}).get("conditions") or []:
        if cond.get("type") == "Ready" and cond.get("status") == "False":
            return False
    for cs in (pod.get("status") or {}).get("containerStatuses") or []:
        ready = cs.get("ready")
        if ready is False:
            return False
        waiting = ((cs.get("state") or {}).get("waiting")) or {}
        if waiting.get("reason"):
            return False
    return True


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
            ts = _parse_ts(
                block.get("startedAt")
                or block.get("finishedAt")
                or block.get("started_at")
                or block.get("finished_at")
                or ""
            )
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
