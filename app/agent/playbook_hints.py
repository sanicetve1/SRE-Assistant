"""Phase 10 — playbook hints for proactive multi-tool investigation.

Surfaces matched playbooks and pending next_tools to agent_think so the LLM
chains tools before producing a final answer. No graph changes.
"""

from app.agent.playbooks import PlaybookEntry, match_playbooks
from app.agent.state import AgentState, Fact


def tool_short_name(qualified: str) -> str:
    short = qualified.split(":", 1)[-1] if ":" in qualified else qualified
    if short == "pods_list_in_namespace":
        return "pods_list"
    return short


def tools_run_this_turn(evidence: list[dict]) -> set[str]:
    return {tool_short_name(item["tool"]) for item in evidence if item.get("ok")}


def tools_attempted_this_turn(evidence: list[dict]) -> set[str]:
    """Tools already tried this turn (success or failure) — do not re-force."""
    return {tool_short_name(item["tool"]) for item in evidence if item.get("tool")}


def pending_playbook_tools(
    facts: list[Fact],
    evidence: list[dict],
    *,
    max_tools: int = 3,
    require_success: bool = True,
) -> list[str]:
    """Tools recommended by playbooks that have not been completed this turn yet.

    require_success=True (hints): only successful runs count.
    require_success=False (force-gather): any attempt counts so we do not loop forever.
    """
    done = (
        tools_run_this_turn(evidence)
        if require_success
        else tools_attempted_this_turn(evidence)
    )
    pending: list[str] = []
    seen: set[str] = set()
    for entry in match_playbooks(facts):
        for tool in entry.next_tools:
            if tool in done or tool in seen:
                continue
            seen.add(tool)
            pending.append(tool)
            if len(pending) >= max_tools:
                return pending
    return pending


def format_playbook_hint_block(state: AgentState) -> str | None:
    """Build investigation hint text from session + turn evidence."""
    from app.agent.report_format import facts_for_playbooks, is_ocp_profile

    if not is_ocp_profile():
        return None

    evidence = state["evidence_this_turn"]
    if not evidence:
        return None

    facts = facts_for_playbooks(state)
    entries = match_playbooks(facts)
    if not entries:
        return None

    run = tools_run_this_turn(evidence)
    pending = pending_playbook_tools(facts, evidence)

    lines: list[str] = [
        "Active investigation playbooks (follow before producing a final answer):"
    ]
    for entry in entries:
        lines.extend(_entry_lines(entry, run))

    if pending:
        lines.append(
            "Do NOT produce a final answer until recommended READ tools are fetched "
            "or a tool returns blocked/error. Call these tools yourself — do not ask "
            "the operator to run equivalent oc get/describe/logs commands."
        )
        lines.append(f"Priority next tool(s): {', '.join(pending)}")
    else:
        lines.append(
            "Recommended playbook read tools for this turn appear complete; "
            "write the Finding from tool Evidence. Operator actions only for writes "
            "or blocked tools."
        )

    return "Investigation playbook hints:\n" + "\n".join(lines)


def _entry_lines(entry: PlaybookEntry, tools_run: set[str]) -> list[str]:
    still = [tool for tool in entry.next_tools if tool not in tools_run]
    lines = [f"- {entry.id}: {entry.explanation}"]
    if still:
        lines.append(f"  Recommended tools not yet run: {', '.join(still)}")
    return lines
