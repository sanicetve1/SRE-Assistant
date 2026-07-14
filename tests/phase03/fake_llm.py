"""Scripted fake LLM for Phase 3 tests — no network, no API key.

Mimics the two methods agent_think uses: bind_tools() and ainvoke().
Captures every prompt so tests can assert on what the model was shown.
"""

from langchain_core.messages import AIMessage


class FakeLLM:
    def __init__(self, responses: list[AIMessage]) -> None:
        self._responses = list(responses)
        self.captured_prompts: list[list] = []
        self.bound_tools: list[dict] | None = None

    def bind_tools(self, tools: list[dict]) -> "FakeLLM":
        self.bound_tools = tools
        return self

    async def ainvoke(self, messages: list) -> AIMessage:
        self.captured_prompts.append(list(messages))
        if not self._responses:
            raise AssertionError("FakeLLM ran out of scripted responses")
        return self._responses.pop(0)


def answer(text: str) -> AIMessage:
    return AIMessage(content=text)


def tool_call(name: str, args: dict, call_id: str = "call_1") -> AIMessage:
    """AIMessage requesting one tool call (name in sanitized OpenAI form)."""
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id}]
    )
