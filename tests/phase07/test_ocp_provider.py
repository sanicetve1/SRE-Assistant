"""TC-42: OCPMCPProvider with injected FakeMCPClient."""

from app.tools.providers.ocp_mcp import OCPMCPProvider
from tests.phase07.fake_mcp import FakeMCPClient


async def test_lists_allowed_tools_from_fake_mcp():
    client = FakeMCPClient()
    provider = OCPMCPProvider(mcp_client=client)
    tools = await provider.list_tools()
    names = {t["name"] for t in tools}
    assert "pods_list" in names
    assert "pods_get" in names
    assert "pods_delete" not in names  # filtered — not in OCP_ALLOWED_TOOLS


async def test_call_tool_returns_parsed_json():
    client = FakeMCPClient()
    provider = OCPMCPProvider(mcp_client=client)
    result = await provider.call_tool(
        "pods_get", {"name": "payment-service-xyz", "namespace": "app-backend"}
    )
    assert result["metadata"]["name"] == "payment-service-xyz"
    assert client.calls[-1] == (
        "pods_get",
        {"name": "payment-service-xyz", "namespace": "app-backend"},
    )
