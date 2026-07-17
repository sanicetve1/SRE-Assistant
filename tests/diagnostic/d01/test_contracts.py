"""Phase D01 — diagnostic contracts and fixtures (TC-D01-*)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.diagnostic import (
    HOP_ORDER,
    SCHEMA_VERSION,
    Diagnosis,
    InvestigationSnapshot,
    engine_binds_verdict,
    engine_enabled,
    engine_steers_gather,
    get_diagnostic_mode,
)
from app.diagnostic.catalog import CauseCatalog, get_default_catalog

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"

TIER1_FIXTURES = (
    "flow-broken-config",
    "flow-degraded-scaled-zero",
    "flow-degraded-readiness",
    "flow-healthy",
    "no-pods-deploy-zero",
    "image-pull",
)


def test_import_public_types():
    assert SCHEMA_VERSION == 1
    assert Diagnosis is not None
    assert InvestigationSnapshot is not None


def test_diagnosis_requires_schema_version_default():
    d = Diagnosis(app="x", namespace="y", status="skipped")
    assert d.schema_version == SCHEMA_VERSION


def test_hop_order_covers_chain():
    assert len(HOP_ORDER) >= 6
    for required in ("route", "service", "endpoints", "workload", "pods", "container"):
        assert required in HOP_ORDER
    # Order: route before endpoints before pods
    assert HOP_ORDER.index("route") < HOP_ORDER.index("endpoints")
    assert HOP_ORDER.index("endpoints") < HOP_ORDER.index("pods")


def test_mode_unset_defaults_off(monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "off")
    assert get_diagnostic_mode() == "off"
    assert engine_enabled() is False
    assert engine_steers_gather() is False
    assert engine_binds_verdict() is False


def test_mode_shadow_parsed(monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "shadow")
    assert get_diagnostic_mode() == "shadow"
    assert engine_enabled() is True
    assert engine_steers_gather() is False
    assert engine_binds_verdict() is False


def test_mode_garbage_falls_back_off(monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "not-a-mode")
    assert get_diagnostic_mode() == "off"


@pytest.mark.parametrize("fixture_id", TIER1_FIXTURES)
def test_tier1_fixture_loads(fixture_id: str):
    path = FIXTURES_DIR / f"{fixture_id}.json"
    assert path.is_file(), f"missing fixture {path}"
    data = json.loads(path.read_text(encoding="utf-8"))
    snap = InvestigationSnapshot.model_validate(data)
    assert snap.schema_version == SCHEMA_VERSION
    assert snap.app
    assert snap.namespace
    assert snap.expected_root_cause is not None


def test_flow_broken_fixture_required_fields():
    data = json.loads((FIXTURES_DIR / "flow-broken-config.json").read_text(encoding="utf-8"))
    snap = InvestigationSnapshot.model_validate(data)
    assert snap.app == "flow-broken"
    assert snap.namespace == "sanicetve1-dev"
    assert snap.expected_root_cause == "config_key_missing"
    assert any(p.symptoms for p in snap.pods)


def test_catalog_tier1_stubs_registered():
    catalog = get_default_catalog()
    assert len(catalog) >= 8
    for cause_id in (
        "scaled_to_zero",
        "config_key_missing",
        "image_pull",
        "healthy",
    ):
        assert catalog.get(cause_id) is not None


def test_catalog_register_custom():
    catalog = CauseCatalog(entries=())
    assert len(catalog) == 0
    from app.diagnostic.catalog import CauseEntry

    catalog.register(
        CauseEntry(id="scaled_to_zero", hop="workload", description="test")
    )
    assert catalog.list_ids() == ["scaled_to_zero"]
    assert catalog.for_hop("workload")[0].id == "scaled_to_zero"


def test_no_graph_nodes_import_diagnostic():
    """D01 modular boundary: agent nodes must not depend on diagnostic yet."""
    root = Path(__file__).resolve().parents[2] / "app" / "agent" / "nodes"
    offenders: list[str] = []
    for path in root.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "app.diagnostic" in text or "from app import diagnostic" in text:
            offenders.append(path.name)
    assert offenders == []


def test_gather_and_full_mode_helpers(monkeypatch):
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "gather")
    assert engine_steers_gather() is True
    assert engine_binds_verdict() is False
    monkeypatch.setattr("app.config.DIAGNOSTIC_ENGINE_MODE", "full")
    assert engine_steers_gather() is True
    assert engine_binds_verdict() is True
