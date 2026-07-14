"""ProviderRegistry — merges providers and routes namespaced tool IDs."""

from app.tools.base import ToolProvider, ToolSchema

SEPARATOR = ":"


class ProviderRegistry:
    def __init__(self, providers: list[ToolProvider]) -> None:
        self._providers: dict[str, ToolProvider] = {p.name: p for p in providers}

    @property
    def provider_names(self) -> list[str]:
        return list(self._providers)

    async def list_tools(self) -> list[ToolSchema]:
        """Merged tool list across all providers, with qualified IDs."""
        merged: list[ToolSchema] = []
        for provider in self._providers.values():
            for tool in await provider.list_tools():
                tool["qualified_name"] = f"{provider.name}{SEPARATOR}{tool['name']}"
                merged.append(tool)
        return merged

    async def call_tool(self, qualified_name: str, args: dict):
        """Dispatch a qualified tool ID ('provider:tool') to its provider."""
        if SEPARATOR not in qualified_name:
            raise ValueError(f"Tool ID '{qualified_name}' is not namespaced")
        provider_name, tool_name = qualified_name.split(SEPARATOR, 1)
        provider = self._providers.get(provider_name)
        if provider is None:
            raise ValueError(f"Unknown provider '{provider_name}'")
        return await provider.call_tool(tool_name, args)


def build_default_registry() -> ProviderRegistry:
    """Registry from TOOL_PROVIDERS config."""
    from app.config import TOOL_PROVIDERS
    from app.tools.providers.mock_math import MockMathProvider
    from app.tools.providers.ocp_mcp import OCPMCPProvider

    factories = {
        "mock-math": MockMathProvider,
        "ocp-mcp": OCPMCPProvider,
    }
    providers = []
    for name in TOOL_PROVIDERS:
        if name not in factories:
            raise ValueError(f"Unknown tool provider '{name}' in TOOL_PROVIDERS")
        providers.append(factories[name]())
    return ProviderRegistry(providers)
