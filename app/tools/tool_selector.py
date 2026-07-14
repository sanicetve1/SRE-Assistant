"""ToolSelector — filters the merged tool list before the LLM sees it.

Phase 2: policy-filtered pass-through (tool count is tiny).
Phase 4+: intent/namespace filtering when multiple providers are registered.
"""

from app.tools.base import ToolSchema
from app.tools.policy import ToolPolicyEngine
from app.tools.registry import ProviderRegistry


class ToolSelector:
    def __init__(self, registry: ProviderRegistry, policy: ToolPolicyEngine) -> None:
        self._registry = registry
        self._policy = policy

    async def select(self, question: str) -> list[ToolSchema]:
        """Return tools relevant for this question, policy-filtered."""
        tools = await self._registry.list_tools()
        return [t for t in tools if self._policy.check(t["qualified_name"])[0]]
