"""AE3 — live usage parsing, percent, and aggregation.

Turns raw ``metrics.k8s.io`` usage strings into normalized numbers, merges them
into the per-container capacity from AE2, and builds the app-level aggregate.
All functions are pure and tolerant of missing/garbage values (return ``None``).
"""

from __future__ import annotations

from typing import Any

from app.schemas.app_resources import AccessState, AppMetrics, PodMetrics

_CPU_SUFFIX = {"n": 1e-6, "u": 1e-3, "m": 1.0}  # → millicores
_MEM_BINARY = {"Ki": 1024, "Mi": 1024**2, "Gi": 1024**3, "Ti": 1024**4, "Pi": 1024**5, "Ei": 1024**6}
_MEM_DECIMAL = {"k": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "P": 1e15, "E": 1e18}


def parse_cpu_millicores(value: str | None) -> float | None:
    """Parse a Kubernetes CPU quantity to millicores."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        if s[-1] in _CPU_SUFFIX:
            return float(s[:-1]) * _CPU_SUFFIX[s[-1]]
        return float(s) * 1000.0  # cores → millicores
    except (ValueError, IndexError):
        return None


def parse_mem_bytes(value: str | None) -> float | None:
    """Parse a Kubernetes memory quantity to bytes."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        if len(s) >= 2 and s[-2:] in _MEM_BINARY:
            return float(s[:-2]) * _MEM_BINARY[s[-2:]]
        if s[-1] in _MEM_DECIMAL:
            return float(s[:-1]) * _MEM_DECIMAL[s[-1]]
        return float(s)  # plain bytes
    except (ValueError, IndexError):
        return None


def compute_pct(
    usage: float | None,
    limit: float | None,
    request: float | None = None,
) -> float | None:
    """Usage as a percent of limit (fallback request). ``None`` if not computable."""
    denom = limit if (limit and limit > 0) else request
    if usage is None or not denom or denom <= 0:
        return None
    return round(usage / denom * 100.0, 1)


def _fmt_millicores(m: float | None) -> str | None:
    if m is None:
        return None
    return f"{int(round(m))}m"


def _fmt_bytes(b: float | None) -> str | None:
    if b is None:
        return None
    mib = b / (1024**2)
    if mib >= 1024:
        return f"{mib / 1024:.1f}Gi"
    return f"{mib:.0f}Mi"


def _usage_by_container(metrics_item: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for c in metrics_item.get("containers", []) or []:
        name = c.get("name", "") or ""
        out[name] = c.get("usage", {}) or {}
    return out


def merge_usage(pods: list[PodMetrics], ctx: Any) -> None:
    """Merge live usage into each pod's containers, in place.

    ``ctx`` is the per-namespace :class:`EnrichmentContext`. When metrics were
    not readable, every pod is flagged with the metrics access state and no
    usage is attached.
    """
    state: AccessState = getattr(ctx, "pod_metrics_state", "no_metrics")
    metrics = getattr(ctx, "pod_metrics", {}) or {}

    for pod in pods:
        if state != "ok":
            pod.metrics_state = state
            continue
        item = metrics.get(pod.name)
        if not item:
            pod.metrics_state = "no_metrics"
            continue
        pod.metrics_state = "ok"
        usage_by_c = _usage_by_container(item)
        for c in pod.containers:
            usage = usage_by_c.get(c.name, {})
            cpu_u = parse_cpu_millicores(usage.get("cpu"))
            mem_u = parse_mem_bytes(usage.get("memory"))
            if cpu_u is not None:
                c.cpu_usage = _fmt_millicores(cpu_u)
                c.cpu_pct = compute_pct(
                    cpu_u,
                    parse_cpu_millicores(c.cpu_limit),
                    parse_cpu_millicores(c.cpu_request),
                )
            if mem_u is not None:
                c.mem_usage = _fmt_bytes(mem_u)
                c.mem_pct = compute_pct(
                    mem_u,
                    parse_mem_bytes(c.mem_limit),
                    parse_mem_bytes(c.mem_request),
                )


def build_app_metrics(pods: list[PodMetrics], ctx: Any) -> AppMetrics:
    """Aggregate usage + allocated limits across all of the app's pods."""
    state: AccessState = getattr(ctx, "pod_metrics_state", "no_metrics")
    am = AppMetrics(metrics_state=state, pod_count=len(pods))
    if state != "ok":
        return am

    cpu_u = cpu_l = mem_u = mem_l = 0.0
    any_cpu_u = any_cpu_l = any_mem_u = any_mem_l = False
    for pod in pods:
        for c in pod.containers:
            cu = parse_cpu_millicores(c.cpu_usage)
            cl = parse_cpu_millicores(c.cpu_limit) or parse_cpu_millicores(c.cpu_request)
            mu = parse_mem_bytes(c.mem_usage)
            ml = parse_mem_bytes(c.mem_limit) or parse_mem_bytes(c.mem_request)
            if cu is not None:
                cpu_u += cu
                any_cpu_u = True
            if cl is not None:
                cpu_l += cl
                any_cpu_l = True
            if mu is not None:
                mem_u += mu
                any_mem_u = True
            if ml is not None:
                mem_l += ml
                any_mem_l = True

    if any_cpu_u:
        am.cpu_usage = _fmt_millicores(cpu_u)
    if any_cpu_l:
        am.cpu_limit = _fmt_millicores(cpu_l)
    if any_mem_u:
        am.mem_usage = _fmt_bytes(mem_u)
    if any_mem_l:
        am.mem_limit = _fmt_bytes(mem_l)
    am.cpu_pct = compute_pct(cpu_u if any_cpu_u else None, cpu_l if any_cpu_l else None)
    am.mem_pct = compute_pct(mem_u if any_mem_u else None, mem_l if any_mem_l else None)
    return am
