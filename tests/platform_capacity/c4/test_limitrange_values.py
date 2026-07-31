"""Phase C4 — LimitRange actual values."""

from __future__ import annotations

from app.scanner.enrichment.namespace_guards import build_limitrange_group


def test_limitrange_detail_shows_defaults():
    read = (
        "ok",
        [
            {
                "metadata": {"name": "lr"},
                "spec": {
                    "limits": [
                        {
                            "type": "Container",
                            "defaultRequest": {"cpu": "100m", "memory": "128Mi"},
                            "default": {"cpu": "500m", "memory": "512Mi"},
                            "min": {"cpu": "50m", "memory": "64Mi"},
                            "max": {"cpu": "1", "memory": "1Gi"},
                        }
                    ]
                },
            }
        ],
        None,
    )
    grp = build_limitrange_group(read)
    detail = grp.items[0].detail or ""
    assert "req 100m/128Mi" in detail
    assert "lim 500m/512Mi" in detail
    assert "min 50m/64Mi" in detail
    assert "max 1/1Gi" in detail


def test_limitrange_type_only_fallback():
    read = ("ok", [{"metadata": {"name": "lr"}, "spec": {"limits": [{"type": "Pod"}]}}], None)
    grp = build_limitrange_group(read)
    assert "no defaults" in (grp.items[0].detail or "")


def test_limitrange_empty_not_used():
    grp = build_limitrange_group(("ok", [], None))
    assert grp.state == "not_used"
