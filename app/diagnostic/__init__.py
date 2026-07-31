"""Diagnostic engine package — Phase D01 contracts.

No graph integration yet. Import types freely; runtime mode defaults to ``off``.
"""

from app.diagnostic.engine import diagnose
from app.diagnostic.platform_snapshot import build_platform_snapshot
from app.diagnostic.snapshot import build_scan_snapshot
from app.diagnostic.modes import (
    engine_binds_verdict,
    engine_enabled,
    engine_steers_gather,
    get_diagnostic_mode,
)
from app.diagnostic.types import (
    HOP_ORDER,
    SCHEMA_VERSION,
    CauseId,
    Diagnosis,
    EvidenceFact,
    HopId,
    HopObservation,
    InvestigationSnapshot,
    NextProbe,
    OperatorAction,
    PlatformRollout,
    PlatformSnapshot,
    PodInfo,
    WorkloadInfo,
)

__all__ = [
    "SCHEMA_VERSION",
    "HOP_ORDER",
    "CauseId",
    "Diagnosis",
    "EvidenceFact",
    "HopId",
    "HopObservation",
    "InvestigationSnapshot",
    "NextProbe",
    "OperatorAction",
    "PlatformRollout",
    "PlatformSnapshot",
    "PodInfo",
    "WorkloadInfo",
    "diagnose",
    "build_scan_snapshot",
    "build_platform_snapshot",
    "get_diagnostic_mode",
    "engine_enabled",
    "engine_steers_gather",
    "engine_binds_verdict",
]
