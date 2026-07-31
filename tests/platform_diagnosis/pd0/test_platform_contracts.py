"""PD0 — PlatformSnapshot contracts + snapshot wiring."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.diagnostic import build_platform_snapshot, build_scan_snapshot
from app.diagnostic.types import InvestigationSnapshot, PlatformRollout, PlatformSnapshot

FIXTURES = Path(__file__).resolve().parent.parent.parent / "diagnostic" / "fixtures"


def test_platform_snapshot_round_trip():
    snap = PlatformSnapshot(
        rollout=PlatformRollout(kind="Deployment", desired=2, ready=1, stuck=True),
        quota_exceeded=True,
        network_policy_count=2,
    )
    data = snap.model_dump()
    assert PlatformSnapshot.model_validate(data).quota_exceeded is True


def test_build_scan_snapshot_attaches_platform():
    plat = PlatformSnapshot(network_policy_count=1, network_policy_isolated=True)
    snap = build_scan_snapshot(
        namespace="ns",
        app="api",
        hops=[{"id": "pods", "status": "pass", "detail": "ok"}],
        platform=plat,
    )
    assert snap.platform is not None
    assert snap.platform.network_policy_count == 1


def test_platform_from_enrichment_dict():
    enrichment = {
        "rollout": {
            "kind": "Deployment",
            "desired": 2,
            "ready": 1,
            "updated": 1,
            "available": 1,
            "detail": "rollout in progress (1/2 updated)",
        },
        "resources": [
            {
                "kind": "NetworkPolicy",
                "state": "ok",
                "items": [{"kind": "NetworkPolicy", "name": "deny-all", "detail": "isolated (no rules)"}],
            }
        ],
    }
    plat = build_platform_snapshot(enrichment=enrichment)
    assert plat is not None
    assert plat.network_policy_count == 1
    assert plat.network_policy_isolated is True
    assert plat.rollout is not None
    assert plat.rollout.stuck is True


def test_investigation_snapshot_fixture_has_platform_field():
    data = json.loads((FIXTURES / "pd-quota-exceeded.json").read_text(encoding="utf-8"))
    snap = InvestigationSnapshot.model_validate(data)
    assert snap.platform is not None
    assert snap.platform.quota_exceeded is True


def test_flag_defaults_off(monkeypatch):
    monkeypatch.delenv("DIAGNOSTIC_PLATFORM_CAUSES", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: None)
    import importlib

    import app.config as cfg

    importlib.reload(cfg)
    assert cfg.DIAGNOSTIC_PLATFORM_CAUSES is False
