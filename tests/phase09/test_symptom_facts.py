"""TC-92/TC-93: OCPFactExtractor symptom and severity facts."""

from app.agent.fact_extractor import OCPFactExtractor
from tests.phase07.fake_mcp import (
    BUILD_POD_COMPLETED,
    CRASHLOOP_POD,
    HEALTHY_POD_LIST,
    IMAGE_PULL_POD,
)


def test_crashloop_emits_symptom_and_high_severity():
    extractor = OCPFactExtractor()
    facts, _ = extractor.extract(
        [
            {
                "tool": "ocp-mcp:pods_get",
                "args": {"name": "redis-abc", "namespace": "app-backend"},
                "ok": True,
                "output": CRASHLOOP_POD,
            }
        ],
        turn=1,
    )
    by_key = {(f["key"], f["value"]) for f in facts}
    assert ("symptom", "CrashLoopBackOff") in by_key
    assert ("severity", "high") in by_key


def test_image_pull_emits_symptom():
    extractor = OCPFactExtractor()
    facts, _ = extractor.extract(
        [
            {
                "tool": "ocp-mcp:pods_get",
                "args": {},
                "ok": True,
                "output": IMAGE_PULL_POD,
            }
        ],
        turn=1,
    )
    assert any(
        f["key"] == "symptom" and f["value"] == "ImagePullBackOff" for f in facts
    )


def test_completed_build_pod_emits_info_severity():
    extractor = OCPFactExtractor()
    facts, _ = extractor.extract(
        [
            {
                "tool": "ocp-mcp:pods_list",
                "args": {"namespace": "sanicetve1-dev"},
                "ok": True,
                "output": HEALTHY_POD_LIST,
            }
        ],
        turn=1,
    )
    build_facts = [
        f
        for f in facts
        if "code-with-quarkus-1-build" in f["subject"]
    ]
    assert any(f["key"] == "phase" and f["value"] == "Completed" for f in build_facts)
    assert any(f["key"] == "severity" and f["value"] == "info" for f in build_facts)
    assert not any(f["key"] == "symptom" for f in build_facts)
