"""DD4: bounded LLM fallback for apps the deterministic engine can't classify.

Only apps whose ``diagnosis.status == "inconclusive"`` are eligible. This runs
inside the background dashboard scan (never the request path), is capped per
scan, and degrades to the deterministic verdict on any error. Results are
flagged ``llm_derived: true`` so the UI can distinguish them.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from app import config as app_config

logger = logging.getLogger(__name__)

_SYSTEM = (
    "You are an OpenShift SRE assistant. The deterministic engine could not "
    "classify this app. Given the failing hops and evidence, give a concise "
    "likely root cause and 1-2 concrete oc commands an operator could run. "
    "Keep it under 100 words. Do not invent resource names not shown."
)


def apply_llm_fallback(
    report: dict[str, Any],
    *,
    llm_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Attach an LLM narrative to inconclusive apps in a report dict (in place).

    No-op when ``DASHBOARD_LLM_FALLBACK`` is off. Returns the same report.
    """
    if not getattr(app_config, "DASHBOARD_LLM_FALLBACK", False):
        return report

    apps = report.get("apps") or []
    eligible = [a for a in apps if _is_inconclusive(a)]
    if not eligible:
        return report

    max_apps = int(getattr(app_config, "DASHBOARD_LLM_FALLBACK_MAX_APPS", 3))
    factory = llm_factory or _default_factory
    llm = None

    for app in eligible[:max_apps]:
        try:
            if llm is None:
                llm = factory()
            narrative = _invoke(llm, app)
            if narrative:
                diag = app["diagnosis"]
                diag["llm_derived"] = True
                diag["llm_summary"] = narrative
        except Exception:
            logger.warning(
                "LLM fallback failed for %s; keeping deterministic verdict",
                app.get("app"),
                exc_info=True,
            )
    return report


def _is_inconclusive(app: dict) -> bool:
    diag = app.get("diagnosis") or {}
    return diag.get("status") == "inconclusive"


def _default_factory():
    from app.agent.llm import build_llm

    return build_llm()


def _invoke(llm: Any, app: dict) -> str:
    diag = app.get("diagnosis") or {}
    hops = app.get("hops") or []
    hop_lines = "; ".join(
        f"{h.get('label') or h.get('id')}={h.get('status')} ({h.get('detail')})"
        for h in hops
        if h.get("status") in {"fail", "warn"}
    )
    evidence = "; ".join(
        f"{e.get('ref', '')}: {e.get('fact', '')}" for e in diag.get("evidence") or []
    )
    user = (
        f"App: {app.get('app')} in namespace {app.get('namespace')}.\n"
        f"Failing hops: {hop_lines or 'unknown'}.\n"
        f"Evidence: {evidence or 'none'}.\n"
        f"Give the likely root cause and operator commands."
    )
    result = llm.invoke(
        [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": user},
        ]
    )
    content = getattr(result, "content", None)
    if content is None and isinstance(result, str):
        content = result
    return str(content or "").strip()
