"""D07 — scoping + expanded catalog."""

from __future__ import annotations

import json
from pathlib import Path

from app.diagnostic.engine import diagnose
from app.diagnostic.scope import scope_snapshot
from app.diagnostic.types import EventInfo, InvestigationSnapshot, PodInfo
from app.diagnostic.catalog import get_default_catalog, reset_default_catalog

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _load(name: str) -> InvestigationSnapshot:
    return InvestigationSnapshot.model_validate(
        json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    )


def test_neighbor_events_filtered():
    snap = InvestigationSnapshot(
        namespace="sanicetve1-dev",
        app="flow-degraded",
        pods=[
            PodInfo(name="flow-degraded-0", phase="Running"),
            PodInfo(name="flow-broken-abc", phase="Pending"),
        ],
        events=[
            EventInfo(
                message="couldn't find key DATABASE_URL in ConfigMap flow-broken-config",
                involved_name="flow-broken-abc",
            ),
            EventInfo(
                message="Scaled down replica set for flow-degraded",
                involved_name="flow-degraded-0",
            ),
        ],
    )
    scoped = scope_snapshot(snap)
    assert all(p.name.startswith("flow-degraded") for p in scoped.pods)
    assert not any("flow-broken" in e.message for e in scoped.events)
    assert any("flow-degraded" in e.message for e in scoped.events)


def test_catalog_has_at_least_12_causes():
    reset_default_catalog()
    assert len(get_default_catalog()) >= 12


def test_new_cause_fixtures():
    for name in (
        "oom-killed",
        "volume-mount-failed",
        "pod-unschedulable",
        "route-missing",
    ):
        snap = _load(name)
        d = diagnose(snap)
        assert d.root_cause == snap.expected_root_cause, (
            f"{name}: {d.root_cause} != {snap.expected_root_cause}"
        )
        assert d.status == "complete"
