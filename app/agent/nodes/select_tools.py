"""select_tools node: filter the merged provider tool list for this turn."""

import logging

from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.tools.tool_selector import ToolSelector

logger = logging.getLogger(__name__)


def make_select_tools(selector: ToolSelector):
    async def select_tools(state: AgentState, config: RunnableConfig) -> AgentState:
        tools = await selector.select(state["current_question"])
        state["selected_tools"] = [dict(t) for t in tools]
        logger.info("select_tools: %d tool(s) available", len(tools))
        return state

    return select_tools
