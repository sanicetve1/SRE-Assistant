"""AE4 — build per-kind :class:`ResourceGroup`s for an app.

Combines the per-namespace guarded reads (from the context) with the app's
referenced names (from :mod:`references`) to produce, per kind, one of:
``ok`` (+items), ``not_used``, ``rbac_denied``, or ``unavailable``.
"""

from __future__ import annotations

from typing import Any, Callable

from app.schemas.app_resources import AccessState, ResourceGroup, ResourceRef


def _get(d: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(d, dict):
        return default
    for key in keys:
        val = d.get(key)
        if val is not None:
            return val
    return default


def _name(obj: dict) -> str:
    return (obj.get("metadata", {}) or {}).get("name", "") or ""


def _cm_detail(cm: dict) -> str | None:
    keys = len((cm.get("data") or {})) + len(_get(cm, "binaryData", "binary_data", default={}) or {})
    return f"{keys} keys" if keys else None


def _secret_detail(sec: dict, *, is_pull: bool = False) -> str | None:
    from app.scanner.enrichment.pull_secret import pull_secret_detail, pull_secret_status

    if is_pull or sec.get("type") == "kubernetes.io/dockerconfigjson":
        status = pull_secret_status(sec)
        return pull_secret_detail(_name(sec), status)
    typ = sec.get("type")
    keys = len((sec.get("data") or {}))
    if typ and keys:
        return f"{typ} · {keys} keys"
    return typ or (f"{keys} keys" if keys else None)


def _secret_group(
    read: tuple[AccessState, Any, str | None] | None,
    ref_names: set[str],
    pull_names: set[str],
) -> ResourceGroup:
    from app.scanner.enrichment.pull_secret import pull_secret_detail, pull_secret_status

    if read is None:
        return ResourceGroup(kind="Secret", state="unavailable", note="not supported by client")
    state, data, note = read
    if state != "ok":
        return ResourceGroup(kind="Secret", state=state, note=note)

    by_name = {_name(obj): obj for obj in (data or []) if _name(obj)}
    items: list[ResourceRef] = []
    for name in sorted(ref_names):
        obj = by_name.get(name)
        is_pull = name in pull_names
        if obj is None and is_pull:
            items.append(
                ResourceRef(
                    kind="Secret",
                    name=name,
                    detail=pull_secret_detail(name, "missing"),
                )
            )
            continue
        if obj is None:
            continue
        detail = _secret_detail(obj, is_pull=is_pull)
        items.append(ResourceRef(kind="Secret", name=name, detail=detail))

    if not items:
        return ResourceGroup(kind="Secret", state="not_used")
    return ResourceGroup(kind="Secret", state="ok", items=items)


def _pvc_detail(pvc: dict) -> str | None:
    phase = (pvc.get("status", {}) or {}).get("phase")
    spec = pvc.get("spec", {}) or {}
    sc = _get(spec, "storageClassName", "storage_class_name")
    requests = (spec.get("resources", {}) or {}).get("requests", {}) or {}
    size = requests.get("storage")
    parts = [p for p in (phase, sc, size) if p]
    return " · ".join(parts) if parts else None


def _group_from_refs(
    kind: str,
    read: tuple[AccessState, Any, str | None] | None,
    ref_names: set[str],
    detail_fn: Callable[[dict], str | None],
) -> ResourceGroup:
    if read is None:
        return ResourceGroup(kind=kind, state="unavailable", note="not supported by client")
    state, data, note = read
    if state != "ok":
        return ResourceGroup(kind=kind, state=state, note=note)
    items = [
        ResourceRef(kind=kind, name=_name(obj), detail=detail_fn(obj))
        for obj in (data or [])
        if _name(obj) in ref_names
    ]
    if not items:
        return ResourceGroup(kind=kind, state="not_used")
    items.sort(key=lambda r: r.name)
    return ResourceGroup(kind=kind, state="ok", items=items)


def _hpa_group(
    read: tuple[AccessState, Any, str | None] | None,
    workload_kind: str | None,
    app_name: str,
) -> ResourceGroup:
    if read is None:
        return ResourceGroup(kind="HPA", state="unavailable", note="not supported by client")
    state, data, note = read
    if state != "ok":
        return ResourceGroup(kind="HPA", state=state, note=note)

    items: list[ResourceRef] = []
    for hpa in data or []:
        spec = hpa.get("spec", {}) or {}
        tgt = _get(spec, "scaleTargetRef", "scale_target_ref", default={}) or {}
        tgt_kind = tgt.get("kind")
        tgt_name = tgt.get("name")
        matches = tgt_name == app_name and (workload_kind is None or tgt_kind == workload_kind)
        if not matches:
            continue
        mn = _get(spec, "minReplicas", "min_replicas", default=1)
        mx = _get(spec, "maxReplicas", "max_replicas")
        detail = f"{mn}→{mx}" if mx is not None else None
        items.append(ResourceRef(kind="HPA", name=_name(hpa), detail=detail))

    if not items:
        return ResourceGroup(kind="HPA", state="not_used")
    items.sort(key=lambda r: r.name)
    return ResourceGroup(kind="HPA", state="ok", items=items)


def build_resource_groups(
    *,
    matched_pods: list[dict],
    workload_kind: str | None,
    app_name: str,
    ctx: Any,
) -> list[ResourceGroup]:
    from app.scanner.enrichment.references import referenced_names

    reads = getattr(ctx, "reads", {}) or {}
    refs = referenced_names(matched_pods)

    return [
        _group_from_refs("ConfigMap", reads.get("ConfigMap"), refs["configmaps"], _cm_detail),
        _secret_group(reads.get("Secret"), refs["secrets"], refs.get("pull_secrets", set())),
        _group_from_refs("PVC", reads.get("PVC"), refs["pvcs"], _pvc_detail),
        _hpa_group(reads.get("HPA"), workload_kind, app_name),
    ]
