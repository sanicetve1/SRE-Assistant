"""Diagnostic engine feature modes (D01).

Default is ``off`` — zero behavior change until later phases opt in.
"""

from __future__ import annotations

from typing import Literal

from app import config as app_config

DiagnosticMode = Literal["off", "shadow", "gather", "full"]

_VALID: frozenset[str] = frozenset({"off", "shadow", "gather", "full"})


def get_diagnostic_mode() -> DiagnosticMode:
    raw = (getattr(app_config, "DIAGNOSTIC_ENGINE_MODE", None) or "off").strip().lower()
    if raw not in _VALID:
        return "off"
    return raw  # type: ignore[return-value]


def engine_enabled() -> bool:
    """True when the engine may run at all (shadow and above)."""
    return get_diagnostic_mode() != "off"


def engine_steers_gather() -> bool:
    return get_diagnostic_mode() in {"gather", "full"}


def engine_binds_verdict() -> bool:
    return get_diagnostic_mode() == "full"
