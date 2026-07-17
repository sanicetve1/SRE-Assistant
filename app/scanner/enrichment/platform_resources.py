"""AE8+ — platform-scoped resource groups (namespace / cluster guards)."""

from __future__ import annotations

from typing import Any

from app.schemas.app_resources import AccessState, ResourceGroup, ResourceRef
from app.scanner.enrichment.namespace_guards import (
    build_limitrange_group,
    build_quota_group,
)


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


def _labels_match(selector: dict | None, pod_labels: dict) -> bool:
    if not selector:
        return True
    match_labels = _get(selector, "matchLabels", "match_labels", default={}) or {}
    for key, val in match_labels.items():
        if pod_labels.get(key) != val:
            return False
    return True


def _policy_detail(spec: dict) -> str:
    ingress = bool(spec.get("ingress"))
    egress = bool(spec.get("egress"))
    types = spec.get("policyTypes") or spec.get("policy_types") or []
    if ingress and egress:
        return "ingress + egress"
    if ingress:
        return "ingress"
    if egress:
        return "egress"
    if "Ingress" in types and "Egress" in types:
        return "ingress + egress (policyTypes)"
    if "Ingress" in types:
        return "ingress (policyTypes)"
    if "Egress" in types:
        return "egress (policyTypes)"
    return "isolated (no rules)"


def build_network_policy_group(
    read: tuple[AccessState, Any, str | None] | None,
    matched_pods: list[dict],
) -> ResourceGroup:
    if read is None:
        return ResourceGroup(kind="NetworkPolicy", state="unavailable", note="not supported by client")
    state, data, note = read
    if state != "ok":
        return ResourceGroup(kind="NetworkPolicy", state=state, note=note)

    pod_labels = [
        (p.get("metadata", {}) or {}).get("labels", {}) or {} for p in (matched_pods or [])
    ]
    items: list[ResourceRef] = []
    for pol in data or []:
        spec = pol.get("spec", {}) or {}
        pod_sel = _get(spec, "podSelector", "pod_selector", default={}) or {}
        if not pod_labels:
            continue
        if any(_labels_match(pod_sel, labels) for labels in pod_labels):
            items.append(
                ResourceRef(
                    kind="NetworkPolicy",
                    name=_name(pol),
                    detail=_policy_detail(spec),
                )
            )
    if not items:
        return ResourceGroup(kind="NetworkPolicy", state="not_used")
    items.sort(key=lambda r: r.name)
    return ResourceGroup(kind="NetworkPolicy", state="ok", items=items)


def _pdb_matches(
    spec: dict,
    *,
    matched_pods: list[dict],
    workload_kind: str | None,
    app_name: str,
) -> bool:
    tgt = _get(spec, "scaleTargetRef", "scale_target_ref")
    if tgt and tgt.get("name") == app_name:
        tk = tgt.get("kind")
        if workload_kind is None or tk == workload_kind:
            return True
    sel = spec.get("selector") or {}
    match_labels = _get(sel, "matchLabels", "match_labels", default={}) or {}
    if not match_labels:
        return False
    for pod in matched_pods or []:
        labels = (pod.get("metadata", {}) or {}).get("labels", {}) or {}
        if all(labels.get(k) == v for k, v in match_labels.items()):
            return True
    return False


def build_pdb_group(
    read: tuple[AccessState, Any, str | None] | None,
    matched_pods: list[dict],
    workload_kind: str | None,
    app_name: str,
) -> ResourceGroup:
    if read is None:
        return ResourceGroup(kind="PDB", state="unavailable", note="not supported by client")
    state, data, note = read
    if state != "ok":
        return ResourceGroup(kind="PDB", state=state, note=note)

    items: list[ResourceRef] = []
    for pdb in data or []:
        spec = pdb.get("spec", {}) or {}
        if not _pdb_matches(
            spec,
            matched_pods=matched_pods,
            workload_kind=workload_kind,
            app_name=app_name,
        ):
            continue
        min_av = spec.get("minAvailable") or spec.get("min_available")
        max_un = spec.get("maxUnavailable") or spec.get("max_unavailable")
        detail = None
        if min_av is not None:
            detail = f"minAvailable={min_av}"
        elif max_un is not None:
            detail = f"maxUnavailable={max_un}"
        items.append(ResourceRef(kind="PDB", name=_name(pdb), detail=detail))

    if not items:
        return ResourceGroup(kind="PDB", state="not_used")
    items.sort(key=lambda r: r.name)
    return ResourceGroup(kind="PDB", state="ok", items=items)


def build_route_tls_group(route: dict | None) -> ResourceGroup:
    if route is None:
        return ResourceGroup(kind="Route", state="not_used")
    spec = route.get("spec", {}) or {}
    meta = route.get("metadata", {}) or {}
    name = meta.get("name", "") or "route"
    tls = spec.get("tls")
    if not tls:
        term = spec.get("termination") or "edge (default)"
        return ResourceGroup(
            kind="Route",
            state="ok",
            items=[ResourceRef(kind="Route", name=name, detail=f"no TLS · {term}")],
        )
    term = tls.get("termination") or spec.get("termination") or "edge"
    insecure = tls.get("insecureEdgeTerminationPolicy") or tls.get("insecure_edge_termination_policy")
    parts = [f"TLS · {term}"]
    if insecure:
        parts.append(f"insecure={insecure}")
    host = spec.get("host")
    if host:
        parts.append(host)
    return ResourceGroup(
        kind="Route",
        state="ok",
        items=[ResourceRef(kind="Route", name=name, detail=" · ".join(parts))],
    )


def build_scc_group(matched_pods: list[dict]) -> ResourceGroup:
    names: set[str] = set()
    for pod in matched_pods or []:
        meta = pod.get("metadata", {}) or {}
        ann = meta.get("annotations", {}) or {}
        scc = ann.get("openshift.io/scc") or ann.get(
            "security.openshift.io/validated-scc-name"
        )
        if scc:
            names.add(str(scc))
    if not names:
        return ResourceGroup(kind="SCC", state="not_used")
    items = [ResourceRef(kind="SCC", name=n) for n in sorted(names)]
    return ResourceGroup(kind="SCC", state="ok", items=items)


def build_service_account_group(
    read: tuple[AccessState, Any, str | None] | None,
    matched_pods: list[dict],
) -> ResourceGroup:
    sa_names: set[str] = set()
    for pod in matched_pods or []:
        spec = pod.get("spec", {}) or {}
        sa = _get(spec, "serviceAccountName", "service_account_name") or "default"
        sa_names.add(sa)

    if read is None:
        items = [ResourceRef(kind="ServiceAccount", name=n) for n in sorted(sa_names)]
        return ResourceGroup(kind="ServiceAccount", state="unavailable", items=items, note="RoleBindings not readable")

    state, data, note = read
    if state != "ok":
        items = [ResourceRef(kind="ServiceAccount", name=n) for n in sorted(sa_names)]
        return ResourceGroup(kind="ServiceAccount", state=state, items=items, note=note)

    items: list[ResourceRef] = []
    for sa in sorted(sa_names):
        count = 0
        for rb in data or []:
            for subj in (rb.get("subjects") or []):
                if subj.get("kind") == "ServiceAccount" and subj.get("name") == sa:
                    count += 1
                    break
        detail = f"{count} RoleBinding{'s' if count != 1 else ''}" if count else "no RoleBindings"
        items.append(ResourceRef(kind="ServiceAccount", name=sa, detail=detail))
    return ResourceGroup(kind="ServiceAccount", state="ok", items=items)


def build_platform_resource_groups(
    *,
    matched_pods: list[dict],
    workload_kind: str | None,
    app_name: str,
    route: dict | None,
    ctx: Any,
) -> list[ResourceGroup]:
    reads = getattr(ctx, "reads", {}) or {}
    return [
        build_quota_group(reads.get("ResourceQuota")),
        build_limitrange_group(reads.get("LimitRange")),
        build_network_policy_group(reads.get("NetworkPolicy"), matched_pods),
        build_pdb_group(reads.get("PDB"), matched_pods, workload_kind, app_name),
        build_route_tls_group(route),
        build_scc_group(matched_pods),
        build_service_account_group(reads.get("RoleBinding"), matched_pods),
    ]
