"""Refresh Diagnosis onto agent state (D03+)."""

from __future__ import annotations

import logging
from typing import Any

from app.diagnostic.engine import diagnose
from app.diagnostic.modes import engine_enabled
from app.diagnostic.snapshot import build_snapshot_from_state
from app.diagnostic.types import Diagnosis

logger = logging.getLogger(__name__)


def refresh_diagnosis(state: dict[str, Any]) -> Diagnosis | None:
    """Build snapshot, run diagnose, store dict on state['diagnosis']."""
    if not engine_enabled():
        state["diagnosis"] = None
        return None
    if state.get("status") == "clarifying":
        state["diagnosis"] = None
        return None

    try:
        snap = build_snapshot_from_state(state)
        if snap is None:
            state["diagnosis"] = None
            return None
        diagnosis = diagnose(snap)
        state["diagnosis"] = diagnosis.model_dump()
        logger.info(
            "diagnostic: status=%s cause=%s hop=%s confidence=%.2f app=%s",
            diagnosis.status,
            diagnosis.root_cause,
            diagnosis.failing_hop,
            diagnosis.confidence,
            diagnosis.app,
        )
        return diagnosis
    except Exception:
        logger.exception("diagnostic: diagnose failed; leaving path unchanged")
        state["diagnosis"] = None
        return None


def diagnosis_from_state(state: dict[str, Any]) -> Diagnosis | None:
    raw = state.get("diagnosis")
    if not raw:
        return None
    try:
        return Diagnosis.model_validate(raw)
    except Exception:
        return None
