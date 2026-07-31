"""Platform capacity (Option C) — node allocatable + namespace scheduling headroom.

Pure builders over enrichment context reads. No new cluster API calls.
"""

from __future__ import annotations

from typing import Any

from app.scanner.enrichment.usage import compute_pct, parse_cpu_millicores, parse_mem_bytes
from app.schemas.app_resources import AccessState, AppQuotaShare, NodeCapacity
from app.schemas.apps import NamespaceCapacity

_DOCKERCONFIG_TYPE = "kubernetes.io/dockerconfigjson"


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


def _parse_node_capacity(node: dict) -> NodeCapacity:
    status = node.get("status", {}) or {}
    capacity = status.get("capacity", {}) or {}
    allocatable = status.get("allocatable", {}) or {}
    cpu_cap = capacity.get("cpu")
    mem_cap = capacity.get("memory")
    cpu_alloc = allocatable.get("cpu")
    mem_alloc = allocatable.get("memory")
    cpu_cores = parse_cpu_millicores(cpu_alloc) if cpu_alloc else None
    if cpu_cores is not None:
        cpu_cores = cpu_cores / 1000.0
    mem_bytes = parse_mem_bytes(mem_alloc) if mem_alloc else None
    return NodeCapacity(
        name=_name(node),
        cpu_capacity=str(cpu_cap) if cpu_cap is not None else None,
        cpu_allocatable=str(cpu_alloc) if cpu_alloc is not None else None,
        mem_capacity=str(mem_cap) if mem_cap is not None else None,
        mem_allocatable=str(mem_alloc) if mem_alloc is not None else None,
        cpu_allocatable_cores=cpu_cores,
        mem_allocatable_bytes=int(mem_bytes) if mem_bytes is not None else None,
    )


def build_node_capacity(
    read: tuple[AccessState, Any, str | None] | None,
) -> tuple[list[NodeCapacity], AccessState]:
    """Parse cluster node capacity/allocatable from ``ctx.reads['_nodes']``."""
    if read is None:
        return [], "unavailable"
    state, data, _note = read
    if state != "ok":
        return [], state
    nodes = [_parse_node_capacity(n) for n in (data or []) if _name(n)]
    nodes.sort(key=lambda n: n.name)
    return nodes, "ok"


def _container_specs(pod: dict) -> list[dict]:
    spec = pod.get("spec", {}) or {}
    out: list[dict] = list(spec.get("containers", []) or [])
    out.extend(_get(spec, "initContainers", "init_containers", default=[]) or [])
    return out


def sum_pod_requests(pods: list[dict]) -> tuple[float, int]:
    """Sum CPU cores and memory bytes requested by all containers in pods."""
    cpu_m = 0.0
    mem_b = 0
    any_cpu = any_mem = False
    for pod in pods or []:
        for container in _container_specs(pod):
            res = container.get("resources", {}) or {}
            requests = res.get("requests", {}) or {}
            cpu = parse_cpu_millicores(requests.get("cpu"))
            mem = parse_mem_bytes(requests.get("memory"))
            if cpu is not None:
                cpu_m += cpu
                any_cpu = True
            if mem is not None:
                mem_b += int(mem)
                any_mem = True
    cpu_cores = (cpu_m / 1000.0) if any_cpu else 0.0
    return cpu_cores, mem_b if any_mem else 0


def _headroom_pct(alloc: float | int | None, requested: float | int) -> float | None:
    if alloc is None or not alloc or alloc <= 0:
        return None
    remaining = float(alloc) - float(requested)
    return round(max(0.0, remaining / float(alloc) * 100.0), 1)


def count_unschedulable_pods(pods: list[dict], events: list[dict] | None = None) -> int:
    """Count Pending pods with FailedScheduling / insufficient resource signals."""
    event_by_pod: dict[str, list[str]] = {}
    for ev in events or []:
        obj = ev.get("involvedObject") or ev.get("involved_object") or {}
        name = obj.get("name")
        if not name:
            continue
        blob = f"{ev.get('reason', '')} {ev.get('message', '')}".lower()
        event_by_pod.setdefault(name, []).append(blob)

    count = 0
    for pod in pods or []:
        phase = (pod.get("status") or {}).get("phase", "")
        if phase != "Pending":
            continue
        name = _name(pod)
        blobs = " ".join(event_by_pod.get(name, []))
        if any(
            token in blobs
            for token in (
                "failedscheduling",
                "insufficient cpu",
                "insufficient memory",
                "didn't match node selector",
                "didn't match pod affinity",
                "exceeded quota",
            )
        ):
            count += 1
            continue
        if "unschedulable" in blobs or "0/" in blobs and "nodes" in blobs:
            count += 1
    return count


def build_namespace_capacity(
    *,
    pods: list[dict],
    events: list[dict] | None,
    node_read: tuple[AccessState, Any, str | None] | None,
) -> NamespaceCapacity | None:
    """Aggregate scheduling headroom: pod requests vs node allocatable."""
    nodes, node_state = build_node_capacity(node_read)
    if node_state != "ok":
        return NamespaceCapacity(state=node_state, unschedulable_pods=count_unschedulable_pods(pods, events))

    alloc_cpu = 0.0
    alloc_mem = 0
    any_cpu = any_mem = False
    for node in nodes:
        if node.cpu_allocatable_cores is not None:
            alloc_cpu += node.cpu_allocatable_cores
            any_cpu = True
        if node.mem_allocatable_bytes is not None:
            alloc_mem += node.mem_allocatable_bytes
            any_mem = True

    req_cpu, req_mem = sum_pod_requests(pods)
    unsched = count_unschedulable_pods(pods, events)

    return NamespaceCapacity(
        node_count=len(nodes),
        allocatable_cpu_cores=alloc_cpu if any_cpu else None,
        allocatable_mem_bytes=alloc_mem if any_mem else None,
        requested_cpu_cores=req_cpu if req_cpu > 0 else None,
        requested_mem_bytes=req_mem if req_mem > 0 else None,
        cpu_headroom_pct=_headroom_pct(alloc_cpu if any_cpu else None, req_cpu),
        mem_headroom_pct=_headroom_pct(alloc_mem if any_mem else None, req_mem),
        unschedulable_pods=unsched,
        state="ok",
    )


def _quota_hard(quota: dict) -> dict:
    status = quota.get("status", {}) or {}
    hard = status.get("hard") or (quota.get("spec", {}) or {}).get("hard") or {}
    return hard if isinstance(hard, dict) else {}


def _pick_deploy_quota(quotas: list[dict]) -> dict | None:
    """Prefer compute-deploy; skip compute-build (build pods, not app workloads)."""
    by_name = {_name(q): q for q in quotas if _name(q)}
    if "compute-deploy" in by_name:
        return by_name["compute-deploy"]
    for q in quotas:
        name = _name(q)
        if name == "compute-build":
            continue
        hard = _quota_hard(q)
        if "requests.cpu" in hard or "requests.memory" in hard:
            return q
    return None


def _fmt_cpu_cores(cores: float) -> str:
    milli = cores * 1000.0
    if milli < 1000:
        return f"{int(round(milli))}m"
    if abs(cores - round(cores)) < 1e-6:
        return str(int(round(cores)))
    return f"{cores:.2f}".rstrip("0").rstrip(".")


def _fmt_mem_bytes(b: int) -> str:
    gi = b / (1024**3)
    if gi >= 1:
        return f"{gi:.1f}Gi".replace(".0Gi", "Gi")
    mi = b / (1024**2)
    return f"{int(round(mi))}Mi"


def build_app_quota_share(
    matched_pods: list[dict],
    quota_read: tuple[AccessState, Any, str | None] | None,
) -> AppQuotaShare | None:
    """This app's pod requests as a percent of the namespace deploy quota pool."""
    if quota_read is None:
        return AppQuotaShare(state="unavailable", note="ResourceQuota read not available")
    state, data, note = quota_read
    if state != "ok":
        return AppQuotaShare(state=state, note=note)

    quotas = list(data or [])
    if not quotas:
        return AppQuotaShare(state="not_used", note="No ResourceQuota configured")

    deploy = _pick_deploy_quota(quotas)
    if deploy is None:
        return AppQuotaShare(
            state="not_used",
            note="No deploy-style quota with CPU/memory requests found",
        )

    hard = _quota_hard(deploy)
    cpu_hard_s = hard.get("requests.cpu")
    mem_hard_s = hard.get("requests.memory")
    cpu_hard_m = parse_cpu_millicores(str(cpu_hard_s)) if cpu_hard_s is not None else None
    mem_hard_b = parse_mem_bytes(str(mem_hard_s)) if mem_hard_s is not None else None

    req_cpu_cores, req_mem_b = sum_pod_requests(matched_pods)
    req_cpu_m = req_cpu_cores * 1000.0

    cpu_pct = compute_pct(req_cpu_m, cpu_hard_m) if cpu_hard_m else None
    mem_pct = compute_pct(float(req_mem_b), mem_hard_b) if mem_hard_b else None

    return AppQuotaShare(
        state="ok",
        quota_name=_name(deploy),
        cpu_request=_fmt_cpu_cores(req_cpu_cores) if matched_pods else "0",
        cpu_quota=str(cpu_hard_s) if cpu_hard_s is not None else None,
        cpu_pct=cpu_pct,
        mem_request=_fmt_mem_bytes(req_mem_b) if req_mem_b else ("0" if matched_pods else "0"),
        mem_quota=str(mem_hard_s) if mem_hard_s is not None else None,
        mem_pct=mem_pct,
        note=None,
    )
