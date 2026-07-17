"""AE10 — coverage footer (what this card checked vs did not check)."""

from __future__ import annotations

from app.schemas.app_resources import CoverageInfo


def build_coverage(*, has_route: bool, has_pods: bool) -> CoverageInfo:
    """Honest coverage list for the app card enrichment block."""
    checked = [
        "connectivity hops",
        "workload rollout",
        "pod health & restarts",
        "capacity (requests/limits/usage)",
        "referenced ConfigMaps/Secrets/PVCs",
        "HPA for workload",
        "namespace ResourceQuota",
        "namespace LimitRange",
        "NetworkPolicy affecting pods",
        "PodDisruptionBudget",
        "ServiceAccount & RoleBindings",
        "OpenShift SCC (pod annotation)",
        "node conditions",
        "recent events",
    ]
    if has_route:
        checked.append("Route TLS/termination")
    else:
        checked.append("Route TLS (no route on app)")

    not_checked = [
        "cluster operator health",
        "full RBAC permission graph",
        "NetworkPolicy remote namespace peers",
        "certificate expiry / cert-manager",
        "BuildConfig / ImageStream pipeline",
        "multi-namespace dependencies",
    ]
    if not has_pods:
        not_checked.append("live pod metrics (no pods)")

    return CoverageInfo(checked=checked, not_checked=not_checked)
