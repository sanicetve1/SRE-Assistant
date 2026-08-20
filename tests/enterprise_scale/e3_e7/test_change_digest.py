"""SA1 — image digest extraction for change_context."""

from __future__ import annotations

from app.schemas.change_context import ChangeContext
from app.scanner.change_context import (
    _parse_image_id_digest,
    build_change_context,
)


def test_parse_image_id_digest_pullable():
    dig = _parse_image_id_digest(
        "docker-pullable://quay.io/example/app@sha256:abcdef0123456789deadbeef"
    )
    assert dig == "sha256:abcdef0123456789deadbeef"


def test_parse_image_id_digest_bare():
    assert _parse_image_id_digest("sha256:abc") == "sha256:abc"
    assert _parse_image_id_digest("") is None
    assert _parse_image_id_digest("registry.io/app:1.0") is None


def test_build_change_context_attaches_digest():
    ctx = build_change_context(
        workload_kind="Deployment",
        workload={
            "metadata": {
                "annotations": {"kubernetes.io/change-cause": "validate digest"},
                "generation": 3,
            },
            "spec": {
                "replicas": 1,
                "template": {
                    "spec": {"containers": [{"image": "quay.io/demo/crash:broken"}]}
                },
            },
            "status": {"readyReplicas": 0, "observedGeneration": 3},
        },
        pods=[
            {
                "status": {
                    "containerStatuses": [
                        {
                            "name": "app",
                            "imageID": (
                                "docker-pullable://quay.io/demo/crash@sha256:"
                                "11223344556677889900aabbccddeeff0011223344556677"
                            ),
                        }
                    ]
                }
            }
        ],
        events=[],
        app_failing=True,
    )
    assert ctx is not None
    assert ctx.image_digest and ctx.image_digest.startswith("sha256:11223344")
    line = ctx.summary_line() or ""
    assert "sha256:112233445566" in line
    assert "gen 3" in line
    assert "validate digest" in line


def test_summary_line_short_digest():
    ctx = ChangeContext(
        image="registry.example/ns/app:v2",
        image_digest="sha256:" + ("ab" * 32),
    )
    line = ctx.summary_line() or ""
    assert "v2@sha256:abababababab" in line
