"""MockMathProvider — Phase 2 test provider (add / subtract).

Exists to validate the whole agent machinery (graph, state, policy,
registry) without a cluster or LLM. Swapped for OCPMCPProvider in Phase 7.
"""

from app.tools.base import ToolSchema

_NUMBER_PARAMS = {
    "type": "object",
    "properties": {
        "a": {"type": "number"},
        "b": {"type": "number"},
    },
    "required": ["a", "b"],
}


class MockMathProvider:
    name = "mock-math"

    async def list_tools(self) -> list[ToolSchema]:
        return [
            ToolSchema(
                name="add",
                qualified_name=f"{self.name}:add",
                description="Add two numbers a and b",
                parameters=_NUMBER_PARAMS,
                category="read",
            ),
            ToolSchema(
                name="subtract",
                qualified_name=f"{self.name}:subtract",
                description="Subtract b from a",
                parameters=_NUMBER_PARAMS,
                category="read",
            ),
        ]

    async def call_tool(self, name: str, args: dict) -> float:
        a, b = float(args["a"]), float(args["b"])
        if name == "add":
            result = a + b
        elif name == "subtract":
            result = a - b
        else:
            raise ValueError(f"Unknown tool '{name}' for provider '{self.name}'")
        # Return ints cleanly (8 instead of 8.0) for readable answers
        return int(result) if result.is_integer() else result
