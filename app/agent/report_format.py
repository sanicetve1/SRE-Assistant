"""Phase 8 — structured OCP investigation report formatting."""

import re

from app.agent.playbooks import format_playbook_steps, match_playbooks
from app.agent.state import AgentState, Fact

OCP_REPORT_SECTIONS: tuple[str, ...] = (
    "Finding",
    "Evidence",
    "Assessment",
    "Operator actions",
    "Risk",
)


def is_ocp_profile() -> bool:
    from app import config as app_config

    return (
        app_config.FACT_EXTRACTOR_PROFILE == "ocp"
        or "ocp-mcp" in app_config.TOOL_PROVIDERS
    )


def has_report_structure(text: str) -> bool:
    return bool(re.search(r"^##\s+Finding\b", text.strip(), re.IGNORECASE | re.MULTILINE))


def normalize_ocp_report(text: str, *, used_tools: bool) -> str:
    """Ensure investigation answers use the Phase 8 section template.

    Greetings and direct answers (no tools) stay as plain text.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return cleaned
    if not used_tools:
        return cleaned
    if has_report_structure(cleaned):
        return cleaned
    return (
        f"## Finding\n{cleaned}\n\n"
        "## Evidence\n"
        "Based on tool results from this turn (see progress steps above).\n\n"
        "## Assessment\n"
        "Review the finding against the evidence above.\n\n"
        "## Operator actions\n"
        "None — re-ask with a narrower app or namespace if you need a deeper pass.\n\n"
        "## Risk\n"
        "read-only"
    )


def structure_iteration_fallback(evidence: list[dict]) -> str:
    lines = ["## Finding", "Investigation hit the tool-call limit before completing."]
    lines.append("")
    lines.append("## Evidence")
    if evidence:
        for item in evidence:
            if item.get("ok"):
                lines.append(f"- {item['tool']}: {item.get('output')}")
            else:
                lines.append(f"- {item['tool']}: error — {item.get('error')}")
    else:
        lines.append("- No tool evidence captured.")
    lines.extend(
        [
            "",
            "## Assessment",
            "Partial data only — re-ask with a narrower question or raise MAX_TOOL_ITERATIONS.",
            "",
            "## Operator actions",
            "1. Repeat the question focusing on one namespace or pod.",
            "2. Check progress chips for which tools already ran.",
            "",
            "## Risk",
            "read-only",
        ]
    )
    return "\n".join(lines)


_OPERATOR_SECTION = re.compile(
    r"^(##\s+(?:Operator actions|Suggested next steps)\b.*?)(?=^##\s+|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_PLAYBOOK_MARKER = "Playbook ("


def facts_for_playbooks(state: AgentState) -> list[Fact]:
    """Session facts plus this turn's evidence (extracted before save_session)."""
    from app.agent.fact_extractor import build_fact_extractor

    facts = list(state["facts"])
    evidence = state["evidence_this_turn"]
    if not evidence:
        return facts

    extractor = build_fact_extractor()
    new_facts, _ = extractor.extract(evidence, state["turn_count"])
    seen = {(f["subject"], f["key"], f["value"]) for f in facts}
    for fact in new_facts:
        key = (fact["subject"], fact["key"], fact["value"])
        if key not in seen:
            facts.append(fact)
    return facts


def apply_playbook_suggestions(report: str, facts: list[Fact]) -> str:
    """Append deterministic operator actions into ## Operator actions."""
    if not is_ocp_profile() or not facts:
        return report

    entries = match_playbooks(facts)
    if not entries:
        return report

    playbook_text = format_playbook_steps(entries)
    if not playbook_text:
        return report

    cleaned = (report or "").strip()
    if not cleaned:
        return cleaned

    if _PLAYBOOK_MARKER in cleaned:
        return cleaned

    match = _OPERATOR_SECTION.search(cleaned)
    if match:
        section = match.group(1).rstrip()
        # Normalize legacy heading
        if re.match(r"##\s+Suggested next steps\b", section, re.I):
            section = re.sub(
                r"^##\s+Suggested next steps\b",
                "## Operator actions",
                section,
                count=1,
                flags=re.I,
            )
        merged = f"{section}\n{playbook_text}\n"
        return cleaned[: match.start()] + merged + cleaned[match.end() :]

    appendix = f"\n\n## Operator actions\n{playbook_text}\n\n## Risk\nread-only"
    return cleaned + appendix
