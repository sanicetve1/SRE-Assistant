"""LLM client factory and tool-name sanitization.

OpenAI function names must match ``^[a-zA-Z0-9_-]{1,64}$`` — our namespaced
tool IDs contain ':' (e.g. 'mock-math:add'), so they are sanitized before
binding and mapped back when the model requests a call.
"""

from app.config import LLM_API_BASE, LLM_MODEL, OPENAI_API_KEY

SANITIZED_SEP = "__"


def sanitize_tool_name(qualified: str) -> str:
    """'mock-math:add' -> 'mock-math__add' (OpenAI-safe)."""
    return qualified.replace(":", SANITIZED_SEP)


def unsanitize_tool_name(sanitized: str) -> str:
    """'mock-math__add' -> 'mock-math:add' (first separator only)."""
    return sanitized.replace(SANITIZED_SEP, ":", 1)


def tools_to_openai_format(selected_tools: list[dict]) -> list[dict]:
    """Convert ToolSchema dicts to the OpenAI function-tool format."""
    return [
        {
            "type": "function",
            "function": {
                "name": sanitize_tool_name(t["qualified_name"]),
                "description": t["description"],
                "parameters": t["parameters"],
            },
        }
        for t in selected_tools
    ]


def build_llm():
    """Real ChatOpenAI client from env config. Imported lazily so the rest of
    the app (and all non-LLM tests) never require langchain-openai at runtime.
    """
    from langchain_openai import ChatOpenAI

    kwargs: dict = {
        "model": LLM_MODEL,
        "api_key": OPENAI_API_KEY,
        "temperature": 0,
        "timeout": 60,
        "max_retries": 2,
    }
    if LLM_API_BASE:
        kwargs["base_url"] = LLM_API_BASE
    return ChatOpenAI(**kwargs)
