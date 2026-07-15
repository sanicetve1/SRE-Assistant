"""run_tools node: policy check -> provider dispatch -> evidence.

Policy is enforced here before EVERY call — even if an upstream step
requested a blocked tool.
"""

import logging

from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.tools.policy import ToolPolicyEngine
from app.tools.providers.ocp_mcp import normalize_tool_args
from app.tools.registry import SEPARATOR, ProviderRegistry

logger = logging.getLogger(__name__)


def make_run_tools(
    registry: ProviderRegistry,
    policy: ToolPolicyEngine,
    compose_answer: bool = True,
):
    """compose_answer=True (deterministic mode): tool results become the
    final answer directly. False (LLM mode): agent_think composes the answer
    from evidence on the next loop iteration.
    """

    async def run_tools(state: AgentState, config: RunnableConfig) -> AgentState:
        thread_id = config["configurable"]["thread_id"]
        answers: list[str] = []

        for call in state["pending_tool_calls"]:
            qualified, args = call["tool"], call["args"]
            call_id = call.get("id")
            tool_name = qualified.split(SEPARATOR, 1)[-1]
            args = normalize_tool_args(tool_name, args)

            allowed, reason = policy.check(qualified, thread_id=thread_id, args=args)
            if not allowed:
                result = {
                    "tool": qualified, "args": args, "call_id": call_id,
                    "ok": False, "output": None, "error": reason,
                }
                answers.append(f"Tool '{qualified}' was blocked: {reason}")
            else:
                try:
                    output = await registry.call_tool(qualified, args)
                    result = {
                        "tool": qualified, "args": args, "call_id": call_id,
                        "ok": True, "output": output, "error": None,
                    }
                    short_name = qualified.split(SEPARATOR, 1)[1]
                    answers.append(
                        f"{short_name}({_fmt(args.get('a'))}, {_fmt(args.get('b'))}) "
                        f"= {output}"
                    )
                except Exception as exc:  # provider errors become evidence, not crashes
                    result = {
                        "tool": qualified, "args": args, "call_id": call_id,
                        "ok": False, "output": None, "error": str(exc),
                    }
                    answers.append(f"Tool '{qualified}' failed: {exc}")

            state["evidence_this_turn"].append(result)
            logger.info("run_tools: %s ok=%s", qualified, result["ok"])

        state["iteration_count"] += 1
        state["pending_tool_calls"] = []
        if compose_answer and answers:
            state["final_answer"] = "; ".join(answers)
            state["status"] = "answering"
        return state

    return run_tools


def _fmt(value) -> str:
    """Render 5.0 as '5' in answers."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
