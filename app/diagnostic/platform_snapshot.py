"""PD0 — build :class:`PlatformSnapshot` from enrichment or scanner inputs.

Pure functions only — no cluster I/O. The scanner calls this when
``DIAGNOSTIC_PLATFORM_CAUSES`` is on.
"""

from __future__ import annotations

from typing import Any

from app.diagnostic.types import PlatformRollout, PlatformSnapshot


def _get(d: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(d, dict):
        return default
    for key in keys:
        val = d.get(key)
        if val is not None:
            return val
    return default


def _event_blob(events: list[dict] | None) -> str:
    parts: list[str] = []
    for ev in events or []:
        parts.append(str(ev.get("reason") or ""))
        parts.append(str(ev.get("message") or ""))
    return " ".join(parts).lower()


def _rollout_from_workload(
    workload_kind: str | None, workload: dict | None
) -> PlatformRollout | None:
    if not workload:
        return None
    spec = workload.get("spec") or {}
    status = workload.get("status") or {}
    desired = int(spec.get("replicas") or 0)
    ready = int(
        status.get("readyReplicas")
        if status.get("readyReplicas") is not None
        else status.get("ready_replicas") or 0
    )
    updated = int(
        status.get("updatedReplicas")
        if status.get("updatedReplicas") is not None
        else status.get("updated_replicas") or 0
    )
    available = int(
        status.get("availableReplicas")
        if status.get("availableReplicas") is not None
        else status.get("available_replicas") or 0
    )
    stuck = False
    detail: str | None = None
    if desired == 0:
        detail = "scaled to 0"
    elif updated < desired:
        detail = f"rollout in progress ({updated}/{desired} updated)"
        stuck = ready > 0 or available > 0
    elif ready < desired:
        detail = f"{ready}/{desired} ready"
        stuck = True
    else:
        detail = f"{ready}/{desired} ready · up to date"
    return PlatformRollout(
        kind=workload_kind,
        desired=desired,
        ready=ready,
        updated=updated,
        available=available,
        detail=detail,
        stuck=stuck,
    )


def _group_by_kind(resources: list[Any]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for raw in resources or []:
        if hasattr(raw, "model_dump"):
            g = raw.model_dump()
        elif isinstance(raw, dict):
            g = raw
        else:
            continue
        kind = str(g.get("kind") or "")
        if kind:
            out[kind] = g
    return out


def _items_detail_contains(group: dict | None, needle: str) -> bool:
    if not group:
        return False
    needle_l = needle.lower()
    for item in group.get("items") or []:
        detail = str(_get(item, "detail", default="") or "").lower()
        if needle_l in detail:
            return True
    return False


def _pending_pvcs(group: dict | None) -> list[str]:
    if not group:
        return []
    names: list[str] = []
    for item in group.get("items") or []:
        detail = str(_get(item, "detail", default="") or "")
        if "pending" in detail.lower():
            names.append(str(_get(item, "name", default="") or ""))
    return [n for n in names if n]


def _image_pull_secret_missing(
    secret_group: dict | None,
    matched_pods: list[dict] | None,
    blob: str,
) -> bool:
    from app.scanner.enrichment.pull_secret import pods_use_private_registry

    if not pods_use_private_registry(matched_pods or []):
        return False
    pull_fail = "imagepullbackoff" in blob.replace(" ", "") or "errimagepull" in blob.replace(" ", "")
    if not pull_fail and "pull access denied" not in blob and "no basic auth" not in blob:
        return False
    if secret_group:
        for item in secret_group.get("items") or []:
            detail = str(_get(item, "detail", default="") or "").upper()
            if "MISSING" in detail or "INVALID" in detail:
                return True
    return "no basic auth" in blob or "pull access denied" in blob


def _scheduling_headroom_low(cap: Any) -> bool:
    if cap is None:
        return False
    if getattr(cap, "unschedulable_pods", 0) or (isinstance(cap, dict) and cap.get("unschedulable_pods")):
        unsched = getattr(cap, "unschedulable_pods", None) or (cap.get("unschedulable_pods") if isinstance(cap, dict) else 0)
        if unsched:
            return True
    cpu_pct = getattr(cap, "cpu_headroom_pct", None)
    mem_pct = getattr(cap, "mem_headroom_pct", None)
    if isinstance(cap, dict):
        cpu_pct = cap.get("cpu_headroom_pct", cpu_pct)
        mem_pct = cap.get("mem_headroom_pct", mem_pct)
    if cpu_pct is not None and cpu_pct < 5:
        return True
    if mem_pct is not None and mem_pct < 5:
        return True
    return False


def platform_from_enrichment(enrichment: Any) -> PlatformSnapshot | None:
    """Map an :class:`AppEnrichment` (or dict) to platform signals."""
    if enrichment is None:
        return None
    if hasattr(enrichment, "model_dump"):
        data = enrichment.model_dump()
    elif isinstance(enrichment, dict):
        data = enrichment
    else:
        return None

    rollout_raw = data.get("rollout")
    rollout: PlatformRollout | None = None
    if rollout_raw:
        desired = int(_get(rollout_raw, "desired", default=0) or 0)
        ready = int(_get(rollout_raw, "ready", default=0) or 0)
        updated = int(_get(rollout_raw, "updated", default=0) or 0)
        available = int(_get(rollout_raw, "available", default=0) or 0)
        detail = _get(rollout_raw, "detail")
        stuck = False
        if desired > 0 and updated < desired and (ready > 0 or available > 0):
            stuck = True
        elif desired > 0 and ready < desired and updated >= desired:
            stuck = True
        rollout = PlatformRollout(
            kind=_get(rollout_raw, "kind"),
            desired=desired,
            ready=ready,
            updated=updated,
            available=available,
            detail=detail,
            stuck=stuck,
        )

    groups = _group_by_kind(data.get("resources") or [])
    secret_group = groups.get("Secret")
    np_group = groups.get("NetworkPolicy")
    pdb_group = groups.get("PDB")
    pvc_group = groups.get("PVC")
    route_group = groups.get("Route")
    sa_group = groups.get("ServiceAccount")
    quota_group = groups.get("ResourceQuota")

    np_count = len(np_group.get("items") or []) if np_group else 0
    np_isolated = any(
        "isolated" in str(_get(i, "detail", default="")).lower()
        for i in (np_group.get("items") or []) if np_group
    )

    tls_insecure = False
    tls_detail: str | None = None
    if route_group:
        for item in route_group.get("items") or []:
            detail = str(_get(item, "detail", default="") or "")
            tls_detail = detail
            low = detail.lower()
            if "no tls" in low or "insecure=allow" in low or "insecure=redirect" in low:
                tls_insecure = True
            break

    sa_rbac = sa_group is not None and sa_group.get("state") == "rbac_denied"
    sa_no_bindings = _items_detail_contains(sa_group, "no rolebindings")

    quota_exceeded = False
    quota_detail: str | None = None
    if quota_group and quota_group.get("state") == "ok":
        for item in quota_group.get("items") or []:
            quota_detail = _get(item, "detail")
            break

    pdb_detail: str | None = None
    if pdb_group and pdb_group.get("items"):
        pdb_detail = _get(pdb_group["items"][0], "detail")

    return PlatformSnapshot(
        rollout=rollout,
        quota_exceeded=quota_exceeded,
        quota_detail=quota_detail,
        network_policy_count=np_count,
        network_policy_isolated=np_isolated,
        pdb_present=bool(pdb_group and pdb_group.get("items")),
        pdb_detail=pdb_detail,
        pvc_pending=_pending_pvcs(pvc_group),
        secret_key_missing=False,
        route_tls_insecure=tls_insecure,
        route_tls_detail=tls_detail,
        service_account_rbac_denied=sa_rbac,
        service_account_no_bindings=sa_no_bindings,
        image_pull_secret_missing=_image_pull_secret_missing(secret_group, None, ""),
    )


def build_platform_snapshot(
    *,
    workload_kind: str | None = None,
    workload: dict | None = None,
    route: dict | None = None,
    matched_pods: list[dict] | None = None,
    app_events: list[dict] | None = None,
    enrichment: Any = None,
    ctx: Any = None,
    app_name: str = "",
) -> PlatformSnapshot | None:
    """Build platform signals for the diagnostic engine.

    Prefer ``enrichment`` when present (``APP_CARD_ENRICHMENT`` on). Otherwise
    derive from workload/route/events and optional enrichment ``ctx`` reads.
    """
    if enrichment is not None:
        snap = platform_from_enrichment(enrichment)
        if snap is not None:
            blob = _event_blob(app_events)
            if "exceeded quota" in blob or "forbidden: exceeded quota" in blob:
                snap.quota_exceeded = True
            if "couldn't find key" in blob and "secret" in blob:
                snap.secret_key_missing = True
            elif "secret" in blob and "not found" in blob:
                snap.secret_key_missing = True
            groups = _group_by_kind(
                enrichment.model_dump().get("resources")
                if hasattr(enrichment, "model_dump")
                else (enrichment.get("resources") if isinstance(enrichment, dict) else [])
            )
            snap.image_pull_secret_missing = _image_pull_secret_missing(
                groups.get("Secret"), matched_pods, blob
            )
            if ctx is not None:
                reads = getattr(ctx, "reads", {}) or {}
                from app.scanner.enrichment.platform_capacity import build_namespace_capacity

                cap = build_namespace_capacity(
                    pods=matched_pods or [],
                    events=app_events,
                    node_read=reads.get("_nodes"),
                )
                snap.scheduling_headroom_low = _scheduling_headroom_low(cap)
            return snap

    rollout = _rollout_from_workload(workload_kind, workload)
    blob = _event_blob(app_events)
    quota_exceeded = "exceeded quota" in blob or "forbidden: exceeded quota" in blob
    secret_missing = (
        "couldn't find key" in blob and "secret" in blob
    ) or ("secret" in blob and "not found" in blob and "key" in blob)

    np_count = 0
    np_isolated = False
    pdb_present = False
    pdb_detail: str | None = None
    pvc_pending: list[str] = []
    sa_rbac = False
    sa_no_bindings = False
    quota_detail: str | None = None

    if ctx is not None:
        try:
            from app.scanner.enrichment.builder import build_enrichment

            partial = build_enrichment(
                app_name=app_name,
                matched_pods=matched_pods or [],
                workload_kind=workload_kind,
                workload=workload,
                app_events=app_events,
                route=route,
                ctx=ctx,
            )
            derived = platform_from_enrichment(partial)
            if derived is not None:
                derived.quota_exceeded = derived.quota_exceeded or quota_exceeded
                derived.secret_key_missing = derived.secret_key_missing or secret_missing
                if rollout and not derived.rollout:
                    derived.rollout = rollout
                elif rollout and derived.rollout:
                    derived.rollout.stuck = derived.rollout.stuck or rollout.stuck
                return derived
        except Exception:
            pass

    tls_insecure = False
    tls_detail: str | None = None
    if route:
        spec = route.get("spec") or {}
        tls = spec.get("tls")
        if not tls:
            tls_insecure = True
            tls_detail = "no TLS configured"
        else:
            insecure = tls.get("insecureEdgeTerminationPolicy") or tls.get(
                "insecure_edge_termination_policy"
            )
            term = tls.get("termination") or spec.get("termination") or "edge"
            tls_detail = f"TLS · {term}"
            if insecure:
                tls_detail += f" · insecure={insecure}"
                if str(insecure).lower() in {"allow", "redirect"}:
                    tls_insecure = True

    return PlatformSnapshot(
        rollout=rollout,
        quota_exceeded=quota_exceeded,
        quota_detail=quota_detail,
        network_policy_count=np_count,
        network_policy_isolated=np_isolated,
        pdb_present=pdb_present,
        pdb_detail=pdb_detail,
        pvc_pending=pvc_pending,
        secret_key_missing=secret_missing,
        route_tls_insecure=tls_insecure,
        route_tls_detail=tls_detail,
        service_account_rbac_denied=sa_rbac,
        service_account_no_bindings=sa_no_bindings,
    )
