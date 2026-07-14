"""Phase-aware graph compilation.

LLM mode (Phase 3+, requires OPENAI_API_KEY):

    load_session -> resolve_references -> select_tools
        -> agent_think <-> run_tools
               \\-> format_answer -> save_session

Deterministic mode (fallback, no key needed — also used by the
phase01/phase02 test suites):

    load_session -> resolve_references -> select_tools
        -> parse_command -> run_tools -> save_session

save_session runs the FactExtractor (Phase 4) before persisting, so both
modes accumulate facts/active_subjects from tool evidence.

Phase 5: when resolve_references reports confidence below
RESOLUTION_CONFIDENCE_THRESHOLD it sets status="clarifying" and the graph
routes straight to format_answer, which asks a disambiguation question —
no tools run, in either mode.
"""

from langgraph.graph import END, START, StateGraph

from app import config as app_config
from app.agent.fact_extractor import build_fact_extractor
from app.agent.llm import build_llm
from app.agent.nodes.agent_think import make_agent_think
from app.agent.nodes.format_answer import format_answer
from app.agent.nodes.load_session import make_load_session
from app.agent.nodes.parse_command import parse_command
from app.agent.nodes.resolve_references import resolve_references
from app.agent.nodes.run_tools import make_run_tools
from app.agent.nodes.save_session import make_save_session
from app.agent.nodes.select_tools import make_select_tools
from app.agent.session_store import SessionStore
from app.agent.state import AgentState
from app.tools.policy import ToolPolicyEngine, build_policy_engine
from app.tools.registry import ProviderRegistry, build_default_registry
from app.tools.tool_selector import ToolSelector


def graph_mode() -> str:
    """'llm' when an API key is configured, else 'deterministic'."""
    return "llm" if app_config.llm_configured() else "deterministic"


def _route_after_think(state: AgentState) -> str:
    if (
        state["pending_tool_calls"]
        and state["iteration_count"] < app_config.MAX_TOOL_ITERATIONS
    ):
        return "run_tools"
    return "format_answer"


def _route_after_resolve(state: AgentState) -> str:
    """Phase 5: ambiguous references go to clarification, skipping all tools."""
    if state["status"] == "clarifying":
        return "format_answer"
    return "select_tools"


def build_graph(
    store: SessionStore,
    registry: ProviderRegistry | None = None,
    policy: ToolPolicyEngine | None = None,
    llm=None,
):
    """Compile the graph. Pass ``llm`` explicitly (e.g. a fake for tests) or
    leave None to auto-select: real LLM if configured, deterministic otherwise.
    """
    registry = registry or build_default_registry()
    policy = policy or build_policy_engine()
    selector = ToolSelector(registry, policy)

    if llm is None and app_config.llm_configured():
        llm = build_llm()

    builder = StateGraph(AgentState)
    builder.add_node("load_session", make_load_session(store))
    builder.add_node("resolve_references", resolve_references)
    builder.add_node("select_tools", make_select_tools(selector))
    builder.add_node("format_answer", format_answer)
    builder.add_node("save_session", make_save_session(store, build_fact_extractor()))
    builder.add_edge(START, "load_session")
    builder.add_edge("load_session", "resolve_references")
    builder.add_conditional_edges(
        "resolve_references",
        _route_after_resolve,
        {"select_tools": "select_tools", "format_answer": "format_answer"},
    )
    builder.add_edge("format_answer", "save_session")
    builder.add_edge("save_session", END)

    if llm is not None:
        builder.add_node("agent_think", make_agent_think(llm))
        builder.add_node("run_tools", make_run_tools(registry, policy, compose_answer=False))
        builder.add_edge("select_tools", "agent_think")
        builder.add_conditional_edges(
            "agent_think",
            _route_after_think,
            {"run_tools": "run_tools", "format_answer": "format_answer"},
        )
        builder.add_edge("run_tools", "agent_think")
    else:
        builder.add_node("parse_command", parse_command)
        builder.add_node("run_tools", make_run_tools(registry, policy, compose_answer=True))
        builder.add_edge("select_tools", "parse_command")
        builder.add_edge("parse_command", "run_tools")
        builder.add_edge("run_tools", "save_session")

    return builder.compile()
