"""parse_command node — Phase 2 stand-in for agent_think (no LLM yet).

Deterministically parses simple math commands into tool calls:

    "add 5 3"        -> mock-math:add(a=5, b=3)
    "subtract 10 4"  -> mock-math:subtract(a=10, b=4)
    "5 + 3" / "5-3"  -> add / subtract

Anything unrecognized produces no tool calls (save_session echoes instead).
Replaced by the real LLM-backed agent_think in Phase 3.
"""

import logging
import re

from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState

logger = logging.getLogger(__name__)

_WORD_RE = re.compile(
    r"^\s*(add|subtract)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s*$", re.IGNORECASE
)
_INFIX_RE = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*([+-])\s*(-?\d+(?:\.\d+)?)\s*$"
)


def parse_math_command(text: str) -> dict | None:
    """Return a pending tool call dict, or None if not a math command."""
    match = _WORD_RE.match(text)
    if match:
        op, a, b = match.group(1).lower(), match.group(2), match.group(3)
        return {"tool": f"mock-math:{op}", "args": {"a": float(a), "b": float(b)}}

    match = _INFIX_RE.match(text)
    if match:
        a, sign, b = match.group(1), match.group(2), match.group(3)
        op = "add" if sign == "+" else "subtract"
        return {"tool": f"mock-math:{op}", "args": {"a": float(a), "b": float(b)}}

    return None


async def parse_command(state: AgentState, config: RunnableConfig) -> AgentState:
    call = parse_math_command(state["current_question"])
    if call is not None:
        state["pending_tool_calls"] = [call]
        state["status"] = "gathering"
        logger.info("parse_command: %s%s", call["tool"], call["args"])
    else:
        state["pending_tool_calls"] = []
        logger.info("parse_command: no tool command recognized")
    return state
