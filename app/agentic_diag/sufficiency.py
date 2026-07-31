"""Deterministic sufficiency gate before LLM synthesis.

If engine/triage/rollout already make a fix clear, propose a gated non-read
command without requiring the LLM.
"""

from __future__ import annotations

from typing import Any


_WRITE_RISKS = {"write", "delete", "mutate", "high"}


def assess_sufficiency(pack: dict[str, Any]) -> dict[str, Any] | None:
    """Return a gated action dict when evidence is already sufficient, else None."""
    diagnosis = pack.get("diagnosis") or {}
    root = str(diagnosis.get("root_cause") or "").lower()
    triage = pack.get("startup_triage") or {}
    findings = triage.get("findings") or []
    triage_codes = " ".join(str(f.get("code") or f.get("title") or "") for f in findings).lower()
    hops = pack.get("failing_hops") or []
    hop_blob = " ".join(f"{h.get('id')} {h.get('detail')}" for h in hops).lower()
    rollout = pack.get("rollout") or {}
    desired = rollout.get("desired") if isinstance(rollout, dict) else None
    app = pack.get("app") or {}
    name = str(app.get("name") or "app")
    namespace = str(app.get("namespace") or "default")

    # Prefer engine operator_actions that are write/delete.
    for act in diagnosis.get("operator_actions") or []:
        cmd = str(act.get("command") or "").strip()
        risk = str(act.get("risk") or "sensitive").lower()
        if not cmd:
            continue
        if risk in _WRITE_RISKS or _looks_non_read(cmd):
            return {
                "sufficient": True,
                "root_cause": diagnosis.get("root_cause") or "known_from_engine",
                "command": cmd,
                "risk": "delete" if "delete" in risk or " delete " in f" {cmd} " else "write",
                "rationale": str(act.get("reason") or act.get("action") or "Deterministic operator action from diagnosis engine."),
                "source": "diagnosis.operator_actions",
            }

    blob = f"{root} {triage_codes} {hop_blob} {triage.get('top_reason') or ''}".lower()
    scaled = desired == 0 or any(k in blob for k in ("scaled_to_zero", "scaled to zero", "replicas=0", "desired=0"))
    no_pods = any(k in blob for k in ("no_pods", "no matching pods", "pods=0", "hop_pods"))
    image_pull = any(k in blob for k in ("image_pull", "imagepull", "errimagepull", "pullsecret"))

    if scaled or (no_pods and (desired == 0 or desired is None)):
        return {
            "sufficient": True,
            "root_cause": "scaled_to_zero" if scaled else "no_pods",
            "command": f"oc scale deploy/{name} -n {namespace} --replicas=1",
            "risk": "write",
            "rationale": (
                "Deterministic signals indicate no running pods "
                f"(desired={desired}). Scale deployment to restore availability."
            ),
            "source": "sufficiency_gate",
        }

    if image_pull:
        return {
            "sufficient": True,
            "root_cause": "image_pull",
            "command": f"oc describe deploy/{name} -n {namespace}",
            "risk": "sensitive",
            "rationale": "Image pull failure is clear; inspect deploy/image/pull-secret next (sensitive describe).",
            "source": "sufficiency_gate",
        }

    return None


def upgrade_llm_if_advisory(pack: dict[str, Any], llm: dict[str, Any]) -> dict[str, Any]:
    """If LLM ended advisory-only but pack is clear, upgrade to gated non-read action."""
    intent = str(llm.get("next_intent") or "")
    cmd = str(llm.get("proposed_command") or "").strip()
    if intent == "non_read_action" and cmd and _looks_non_read(cmd):
        return llm
    gate = assess_sufficiency(pack)
    if not gate or not gate.get("sufficient"):
        return llm
    # Advisory "check deployment" / done / weak propose → upgrade.
    if intent in {"done", "needs_more_evidence"} or not _looks_non_read(cmd):
        out = dict(llm)
        out["next_intent"] = "non_read_action"
        out["proposed_command"] = str(gate["command"])
        out["proposed_risk"] = str(gate.get("risk") or "write")
        out["root_cause"] = str(gate.get("root_cause") or llm.get("root_cause") or "known")
        out["rationale"] = str(
            gate.get("rationale")
            or "Upgraded advisory LLM result using deterministic sufficiency evidence."
        )
        out["summary"] = str(llm.get("summary") or gate.get("rationale") or out["root_cause"])
        return out
    return llm


def select_targeted_reads(
    requested: list[str],
    *,
    already_used: set[str],
    gaps: list[str],
    limit: int = 2,
) -> list[str]:
    """Pick additional read tools, skipping redundant initial-pack tools when possible."""
    out: list[str] = []
    gap_prefs: list[str] = []
    gap_text = " ".join(gaps).lower()
    if "rollout" in gap_text or "pods empty" in gap_text:
        gap_prefs.append("pods_get")
    if "startup_triage" in gap_text or "events" in gap_text:
        gap_prefs.append("events_list")
    if "operator_actions" in gap_text or "resources" in gap_text:
        gap_prefs.append("resources_list")

    candidates = list(requested) + gap_prefs
    for tool in candidates:
        tool = str(tool)
        if tool not in READONLY_ALLOWLIST_SAFE:
            continue
        if tool in already_used and tool in {"pods_list", "events_list", "resources_list", "pods_log"}:
            # Prefer a more specific unused read instead of repeating the pack tool.
            if "pods_get" not in already_used and "pods_get" not in out:
                tool = "pods_get"
            else:
                continue
        if tool in already_used or tool in out:
            continue
        out.append(tool)
        if len(out) >= limit:
            break
    return out


# Local copy of allowlist names to avoid circular imports at module import time in tests.
READONLY_ALLOWLIST_SAFE = {
    "pods_list",
    "pods_get",
    "pods_log",
    "events_list",
    "resources_list",
    "routes_list",
    "services_list",
    "endpoints_list",
    "networkpolicies_list",
}


def _looks_non_read(cmd: str) -> bool:
    c = cmd.lower()
    return any(
        tok in c
        for tok in (
            " scale ",
            " delete ",
            " patch ",
            " apply ",
            " set image ",
            " rollout restart ",
            " create ",
            " replace ",
        )
    ) or c.startswith("oc scale") or c.startswith("kubectl scale")
