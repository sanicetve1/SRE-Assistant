"""Resource kind classification for App vs Platform card sections."""

from __future__ import annotations

APP_RESOURCE_KINDS = frozenset({"ConfigMap", "Secret", "PVC", "HPA"})

PLATFORM_RESOURCE_KINDS = frozenset(
    {
        "ResourceQuota",
        "LimitRange",
        "NetworkPolicy",
        "PDB",
        "Route",
        "SCC",
        "ServiceAccount",
    }
)
