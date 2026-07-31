"""Phase C3 — pull-secret detection and diagnosis cause."""

from __future__ import annotations

import json
from pathlib import Path

from app.diagnostic.engine import diagnose
from app.diagnostic.types import InvestigationSnapshot
from app.scanner.enrichment.pull_secret import (
    is_private_registry_image,
    pods_use_private_registry,
    pull_secret_status,
)
from app.scanner.enrichment.references import referenced_names
from app.scanner.enrichment.resources import build_resource_groups


def test_referenced_names_pull_secrets():
    pods = [
        {
            "spec": {
                "containers": [{"name": "c", "image": "myco.example.com/app:1"}],
                "imagePullSecrets": [{"name": "regcred"}],
            }
        }
    ]
    refs = referenced_names(pods)
    assert "regcred" in refs["pull_secrets"]
    assert "regcred" in refs["secrets"]


def test_private_registry_heuristic():
    assert is_private_registry_image("myco.example.com/app:1") is True
    assert is_private_registry_image("quay.io/app:1") is False
    assert is_private_registry_image("nginx") is False


def test_pull_secret_missing_in_resource_group():
    pods = [
        {
            "spec": {
                "containers": [{"name": "c", "image": "myco.example.com/app:1"}],
                "imagePullSecrets": [{"name": "regcred"}],
            }
        }
    ]

    class Ctx:
        reads = {
            "Secret": ("ok", [], None),
            "ConfigMap": ("ok", [], None),
            "PVC": ("ok", [], None),
            "HPA": ("ok", [], None),
        }

    groups = build_resource_groups(
        matched_pods=pods, workload_kind="Deployment", app_name="app", ctx=Ctx()
    )
    secret = next(g for g in groups if g.kind == "Secret")
    assert secret.state == "ok"
    assert secret.items[0].detail is not None
    assert "MISSING" in secret.items[0].detail.upper()


def test_pull_secret_status_invalid_type():
    assert pull_secret_status({"type": "Opaque", "data": {"k": "v"}}) == "invalid"


def test_diagnose_image_pull_secret_fixture():
    path = Path(__file__).resolve().parents[2] / "diagnostic" / "fixtures" / "pd-image-pull-secret.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    snap = InvestigationSnapshot.model_validate(data)
    from app import config as app_config

    old = app_config.DIAGNOSTIC_PLATFORM_CAUSES
    app_config.DIAGNOSTIC_PLATFORM_CAUSES = True
    try:
        d = diagnose(snap)
    finally:
        app_config.DIAGNOSTIC_PLATFORM_CAUSES = old
    assert d.root_cause == "image_pull_secret_missing"


def test_pods_use_private_registry():
    pods = [{"spec": {"containers": [{"name": "c", "image": "private.io/x:1"}]}}]
    assert pods_use_private_registry(pods) is True
