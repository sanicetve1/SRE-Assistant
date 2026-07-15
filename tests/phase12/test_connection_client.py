"""TC-137: MCP pod table parsing used by fact extractor (regression guard)."""

from app.tools.providers.ocp_mcp import _normalize_structured_output
from tests.phase07.fake_mcp import SANICETVE1_POD_TABLE


def test_pod_table_normalizes_to_list_json():
    structured = _normalize_structured_output(
        "pods_list_in_namespace",
        {"namespace": "sanicetve1-dev"},
        SANICETVE1_POD_TABLE,
    )
    assert isinstance(structured, dict)
    names = {item["metadata"]["name"] for item in structured["items"]}
    assert "test-imagepull" in names
