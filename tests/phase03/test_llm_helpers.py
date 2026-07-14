"""TC-17: tool-name sanitization and OpenAI format conversion."""

from app.agent.llm import (
    sanitize_tool_name,
    tools_to_openai_format,
    unsanitize_tool_name,
)


def test_sanitize_round_trip():
    assert sanitize_tool_name("mock-math:add") == "mock-math__add"
    assert unsanitize_tool_name("mock-math__add") == "mock-math:add"


def test_tools_to_openai_format():
    tools = [
        {
            "name": "add",
            "qualified_name": "mock-math:add",
            "description": "Add two numbers",
            "parameters": {"type": "object", "properties": {}},
            "category": "read",
        }
    ]
    result = tools_to_openai_format(tools)
    assert result[0]["type"] == "function"
    fn = result[0]["function"]
    assert fn["name"] == "mock-math__add"  # ':' not allowed by OpenAI
    assert fn["description"] == "Add two numbers"
