"""agent_think node: one LLM reasoning turn.

The model sees the system prompt, recent conversation history, the current
question, and this turn's tool exchange so far. It either requests tool calls
(routed to run_tools) or produces a final answer (routed to format_answer).
"""

import logging
import uuid

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig

from app.agent.llm import (
    sanitize_tool_name,
    tools_to_openai_format,
    unsanitize_tool_name,
)
from app.agent.investigation import maybe_force_tool_gathering
from app.agent.playbook_hints import format_playbook_hint_block
from app.agent.prompts import get_system_prompt
from app.agent.state import AgentState

logger = logging.getLogger(__name__)


def _memory_message(state: AgentState) -> SystemMessage | None:
    """Session memory block: known facts plus reference hints for this turn."""
    lines: list[str] = []

    if state["facts"]:
        lines.append("Known facts from this session (most recent last):")
        for fact in state["facts"][-10:]:
            lines.append(
                f"- {fact['subject_type']} {fact['subject']}: "
                f"{fact['key']} = {fact['value']} (turn {fact['turn']})"
            )

    if state["resolution_hints"]:
        lines.append(
            "Reference hints — the user's question likely refers to "
            "(highest confidence first):"
        )
        for hint in state["resolution_hints"]:
            entity = hint["entity"]
            lines.append(
                f"- {entity['type']} {entity['name']} "
                f"(confidence {hint['confidence']:.1f}, {hint['reason']})"
            )

    if not lines:
        return None
    return SystemMessage(content="Session memory:\n" + "\n".join(lines))


def _playbook_hint_message(state: AgentState) -> SystemMessage | None:
    block = format_playbook_hint_block(state)
    if not block:
        return None
    return SystemMessage(content=block)


def _build_messages(state: AgentState) -> list[BaseMessage]:
    messages: list[BaseMessage] = [SystemMessage(content=get_system_prompt())]

    memory = _memory_message(state)
    if memory is not None:
        messages.append(memory)

    playbook_hint = _playbook_hint_message(state)
    if playbook_hint is not None:
        messages.append(playbook_hint)

    for msg in state["messages_recent"]:
        cls = HumanMessage if msg["role"] == "user" else AIMessage
        messages.append(cls(content=msg["content"]))

    messages.append(HumanMessage(content=state["current_question"]))

    # Replay this turn's tool exchange so the model sees its own prior calls
    for item in state["evidence_this_turn"]:
        call_id = item.get("call_id") or f"call_{uuid.uuid4().hex[:8]}"
        messages.append(
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": sanitize_tool_name(item["tool"]),
                        "args": item["args"],
                        "id": call_id,
                    }
                ],
            )
        )
        result_text = (
            str(item["output"]) if item["ok"] else f"ERROR: {item['error']}"
        )
        messages.append(ToolMessage(content=result_text, tool_call_id=call_id))

    return messages


def make_agent_think(llm):
    async def agent_think(state: AgentState, config: RunnableConfig) -> AgentState:
        openai_tools = tools_to_openai_format(state["selected_tools"])
        bound = llm.bind_tools(openai_tools) if openai_tools else llm

        response = await bound.ainvoke(_build_messages(state))

        tool_calls = getattr(response, "tool_calls", None) or []
        if tool_calls:
            state["pending_tool_calls"] = [
                {
                    "id": tc.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                    "tool": unsanitize_tool_name(tc["name"]),
                    "args": tc["args"],
                }
                for tc in tool_calls
            ]
            state["status"] = "gathering"
            logger.info(
                "agent_think: requested %d tool call(s): %s",
                len(tool_calls),
                [c["tool"] for c in state["pending_tool_calls"]],
            )
        else:
            content = response.content
            if isinstance(content, list):  # some models return content parts
                content = "".join(
                    p if isinstance(p, str) else p.get("text", "") for p in content
                )
            state["final_answer"] = content
            state["status"] = "answering"
            # SRE policy: keep gathering with allowed read tools before answering
            if maybe_force_tool_gathering(state):
                logger.info("agent_think: deferred answer — forcing next read tool")
            else:
                logger.info("agent_think: ready to answer")
        return state

    return agent_think
