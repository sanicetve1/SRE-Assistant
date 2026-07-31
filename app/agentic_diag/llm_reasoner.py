"""LLM reasoning helper for agentic deep diagnosis."""

from __future__ import annotations

import json
import logging
from typing import Any

from app import config as app_config

logger = logging.getLogger(__name__)

_SYSTEM = (
    "You are an OpenShift SRE copilot. Use only provided evidence. "
    "Return strict JSON with keys: root_cause, confidence, summary, "
    "next_intent, next_reads, proposed_command, proposed_risk, rationale. "
    "next_intent must be one of: done, needs_more_evidence, non_read_action. "
    "next_reads can only include read tools: pods_list,pods_get,pods_log,events_list,resources_list."
)


def reason_over_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    """Run a single LLM reason step, with deterministic fallback."""
    fallback = _fallback(evidence)
    if not app_config.llm_configured():
        return fallback
    try:
        from app.agent.llm import build_llm

        llm = build_llm()
        user = json.dumps(evidence, separators=(",", ":"), ensure_ascii=True)
        result = llm.invoke(
            [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": user},
            ]
        )
        text = str(getattr(result, "content", "") or "").strip()
        parsed = _parse_json(text)
        if not parsed:
            return fallback
        return _normalize(parsed, fallback)
    except Exception:
        logger.warning("agentic llm reason failed; using fallback", exc_info=True)
        return fallback


def _parse_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except Exception:
            return None
    return None


def _normalize(parsed: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    out = dict(fallback)
    out["root_cause"] = str(parsed.get("root_cause") or fallback["root_cause"])
    try:
        out["confidence"] = float(parsed.get("confidence"))
    except Exception:
        out["confidence"] = fallback["confidence"]
    out["summary"] = str(parsed.get("summary") or fallback["summary"])
    intent = str(parsed.get("next_intent") or fallback["next_intent"])
    if intent not in {"done", "needs_more_evidence", "non_read_action"}:
        intent = fallback["next_intent"]
    out["next_intent"] = intent
    reads = parsed.get("next_reads") or []
    if isinstance(reads, list):
        out["next_reads"] = [str(r) for r in reads[:3]]
    out["proposed_command"] = str(parsed.get("proposed_command") or "")
    risk = str(parsed.get("proposed_risk") or "")
    out["proposed_risk"] = risk if risk in {"write", "delete", "sensitive"} else "sensitive"
    out["rationale"] = str(parsed.get("rationale") or "")
    return out


def _fallback(evidence: dict[str, Any]) -> dict[str, Any]:
    tri = evidence.get("startup_triage") or {}
    findings = tri.get("findings") or []
    hops = evidence.get("failing_hops") or []
    app = evidence.get("app") or {}
    app_name = str(app.get("name") or "app")
    namespace = str(app.get("namespace") or "default")
    rejection = evidence.get("rejection") or {}
    root = "unknown"
    summary = "Needs deeper read checks."
    if findings:
        top = findings[0]
        root = str(top.get("code") or top.get("title") or "startup_issue")
        summary = str(top.get("summary") or summary)
    elif hops:
        root = f"hop_{hops[0].get('id')}"
        summary = str(hops[0].get("detail") or summary)

    blob = f"{root} {summary}".lower()
    out = {
        "root_cause": root,
        "confidence": 0.66,
        "summary": summary,
        "next_intent": "done",
        "next_reads": [],
        "proposed_command": "",
        "proposed_risk": "sensitive",
        "rationale": "Fallback reasoning from deterministic evidence.",
    }

    # After reject: never re-propose the same write path.
    if rejection:
        out["next_intent"] = "done"
        out["summary"] = (
            "Operator rejected the non-read command. Alternate path: continue with "
            "read-only evidence and investigate via describe/logs/events."
        )
        out["rationale"] = "Replanned after rejection using available read evidence."
        out["proposed_command"] = f"oc describe deploy/{app_name} -n {namespace}"
        out["proposed_risk"] = "sensitive"
        return out

    # If prior reasoning already happened and still thin, ask for more reads once.
    if evidence.get("prior_reasoning") and not evidence.get("additional_reads"):
        out["next_intent"] = "needs_more_evidence"
        out["next_reads"] = ["pods_get", "events_list"]
        out["rationale"] = "Uncertainty remains; gather more read evidence."
        return out

    if any(k in blob for k in ("scaled", "replicas=0", "scale to 0", "desired=0")):
        out.update(
            {
                "root_cause": "scaled_to_zero",
                "confidence": 0.82,
                "next_intent": "non_read_action",
                "proposed_command": f"oc scale deploy/{app_name} -n {namespace} --replicas=1",
                "proposed_risk": "write",
                "rationale": "Workload appears intentionally or accidentally scaled to zero.",
            }
        )
    elif any(k in blob for k in ("no matching pods", "no pods", "pods=0", "hop_pods")):
        out.update(
            {
                "root_cause": "no_pods",
                "confidence": 0.8,
                "next_intent": "non_read_action",
                "proposed_command": f"oc scale deploy/{app_name} -n {namespace} --replicas=1",
                "proposed_risk": "write",
                "rationale": "No pods exist for this app; scaling the deployment may restore availability.",
            }
        )
    elif any(k in blob for k in ("imagepull", "errimagepull", "pullsecret", "unauthorized")):
        out.update(
            {
                "root_cause": "image_pull",
                "confidence": 0.78,
                "next_intent": "non_read_action",
                "proposed_command": (
                    f"oc set image deploy/{app_name} "
                    f"{app_name}=IMAGE:TAG -n {namespace}"
                ),
                "proposed_risk": "write",
                "rationale": "Image pull failure detected; correcting image or pull secret is required.",
            }
        )
    elif not findings and not hops:
        out.update(
            {
                "next_intent": "needs_more_evidence",
                "next_reads": ["pods_get", "events_list"],
                "rationale": "Evidence pack is thin; request additional read checks.",
            }
        )
    return out
