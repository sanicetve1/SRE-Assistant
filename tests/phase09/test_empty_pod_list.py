"""Tests for empty pod list normalization and no_pods playbook."""

from app.agent.fact_extractor import OCPFactExtractor
from app.agent.playbooks import match_playbooks
from app.tools.providers.ocp_mcp import _normalize_empty_list


def test_normalize_empty_string_to_explicit_pod_list():
    out = _normalize_empty_list(
        "pods_list",
        {"namespace": "sanicetve1-dev"},
        "",
    )
    assert out["items"] == []
    assert out["namespace"] == "sanicetve1-dev"
    assert "No pods found" in out["summary"]


def test_extractor_emits_pod_count_zero():
    extractor = OCPFactExtractor()
    empty = {
        "apiVersion": "v1",
        "kind": "List",
        "namespace": "sanicetve1-dev",
        "items": [],
        "summary": "No pods found in namespace 'sanicetve1-dev'.",
    }
    facts, _ = extractor.extract(
        [
            {
                "tool": "ocp-mcp:pods_list",
                "args": {"namespace": "sanicetve1-dev"},
                "ok": True,
                "output": empty,
            }
        ],
        turn=1,
    )
    assert any(
        f["key"] == "pod_count" and f["value"] == "0" for f in facts
    )


def test_no_pods_playbook_matches():
    facts = [
        {
            "subject": "sanicetve1-dev",
            "subject_type": "namespace",
            "key": "pod_count",
            "value": "0",
            "source": "test",
            "turn": 1,
        }
    ]
    ids = [p.id for p in match_playbooks(facts)]
    assert ids == ["no_pods_in_namespace"]
