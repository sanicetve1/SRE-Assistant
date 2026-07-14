"""TC-40: OCPFactExtractor parses pod and event tool output."""

import json

from app.agent.fact_extractor import OCPFactExtractor
from tests.phase07.fake_mcp import EVENT_LIST, PAYMENT_POD, POD_LIST


def test_extracts_failing_pod_as_subject():
    extractor = OCPFactExtractor()
    evidence = [
        {
            "tool": "ocp-mcp:pods_list",
            "args": {"namespace": "app-backend"},
            "ok": True,
            "output": POD_LIST,
        }
    ]
    facts, entities = extractor.extract(evidence, turn=1)
    names = {e["name"] for e in entities}
    assert "redis-abc" in names
    assert entities[0]["type"] == "pod"
    assert entities[0]["namespace"] == "app-backend"


def test_extracts_memory_from_pods_get():
    extractor = OCPFactExtractor()
    evidence = [
        {
            "tool": "ocp-mcp:pods_get",
            "args": {"name": "payment-service-xyz", "namespace": "app-backend"},
            "ok": True,
            "output": PAYMENT_POD,
        }
    ]
    facts, _ = extractor.extract(evidence, turn=2)
    keys = {f["key"]: f["value"] for f in facts}
    assert keys.get("memory_request") == "512Mi"
    assert keys.get("memory_limit") == "1Gi"


def test_extracts_event_facts():
    extractor = OCPFactExtractor()
    evidence = [
        {
            "tool": "ocp-mcp:events_list",
            "args": {"namespace": "app-backend"},
            "ok": True,
            "output": EVENT_LIST,
        }
    ]
    facts, _ = extractor.extract(evidence, turn=1)
    assert any(f["key"] == "event" and "BackOff" in f["value"] for f in facts)


def test_parses_json_string_output():
    extractor = OCPFactExtractor()
    evidence = [
        {
            "tool": "ocp-mcp:pods_get",
            "args": {},
            "ok": True,
            "output": json.dumps(PAYMENT_POD),
        }
    ]
    facts, entities = extractor.extract(evidence, turn=1)
    assert facts[0]["subject_type"] == "pod"
    assert "payment-service-xyz" in facts[0]["subject"]
