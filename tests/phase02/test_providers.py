"""TC-10/TC-11: MockMathProvider and ProviderRegistry behavior."""

import pytest

from app.tools.providers.mock_math import MockMathProvider
from app.tools.registry import ProviderRegistry


async def test_mock_math_lists_add_and_subtract():
    provider = MockMathProvider()
    tools = await provider.list_tools()
    names = {t["name"] for t in tools}
    assert names == {"add", "subtract"}
    assert all(t["category"] == "read" for t in tools)


async def test_mock_math_call_tool():
    provider = MockMathProvider()
    assert await provider.call_tool("add", {"a": 5, "b": 3}) == 8
    assert await provider.call_tool("subtract", {"a": 10, "b": 4}) == 6
    assert await provider.call_tool("add", {"a": 1.5, "b": 1}) == 2.5


async def test_registry_namespaces_tool_ids():
    registry = ProviderRegistry([MockMathProvider()])
    tools = await registry.list_tools()
    qualified = {t["qualified_name"] for t in tools}
    assert qualified == {"mock-math:add", "mock-math:subtract"}


async def test_registry_dispatches_qualified_calls():
    registry = ProviderRegistry([MockMathProvider()])
    assert await registry.call_tool("mock-math:add", {"a": 2, "b": 2}) == 4


async def test_registry_rejects_unknown_provider_and_bare_ids():
    registry = ProviderRegistry([MockMathProvider()])
    with pytest.raises(ValueError, match="Unknown provider"):
        await registry.call_tool("nope:add", {"a": 1, "b": 1})
    with pytest.raises(ValueError, match="not namespaced"):
        await registry.call_tool("add", {"a": 1, "b": 1})
