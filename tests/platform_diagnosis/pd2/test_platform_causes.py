"""PD2 — Tier-2 platform cause fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.diagnostic import diagnose
from app.diagnostic.types import InvestigationSnapshot

FIXTURES = Path(__file__).resolve().parent.parent.parent / "diagnostic" / "fixtures"


@pytest.fixture(autouse=True)
def enable_platform_causes(monkeypatch):
    # setattr (not reload): reload re-reads .env and can re-enable the reasoner.
    monkeypatch.setenv("DIAGNOSTIC_PLATFORM_CAUSES", "true")
    monkeypatch.setattr("app.config.DIAGNOSTIC_PLATFORM_CAUSES", True)
    monkeypatch.setattr("app.config.DIAGNOSTIC_REASONING", "off")


def _load(name: str) -> InvestigationSnapshot:
    return InvestigationSnapshot.model_validate(
        json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    )


@pytest.mark.parametrize(
    "fixture",
    [
        "pd-quota-exceeded",
        "pd-network-policy",
        "pd-pvc-pending",
        "pd-route-tls",
    ],
)
def test_platform_fixtures(fixture: str):
    snap = _load(fixture)
    d = diagnose(snap)
    assert d.root_cause == snap.expected_root_cause, (
        f"{fixture}: got {d.root_cause}, expected {snap.expected_root_cause}"
    )
    assert d.status == "complete"
    assert d.confidence >= 0.85
