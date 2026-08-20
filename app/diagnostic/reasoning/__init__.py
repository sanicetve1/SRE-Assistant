"""Fact → Finding → Hypothesis contract reasoner (R0+).

Gated by ``DIAGNOSTIC_REASONING`` (off | shadow | on). Default off keeps
legacy ``score_all`` behavior byte-compatible.
"""

from __future__ import annotations

from app.diagnostic.reasoning.engine import reason
from app.diagnostic.reasoning.findings import Finding, FindingId, compile_findings
from app.diagnostic.reasoning.symptom import SymptomFamilyId, detect_symptom_family
from app.diagnostic.reasoning.deepen import plan_deepen

__all__ = [
    "Finding",
    "FindingId",
    "SymptomFamilyId",
    "compile_findings",
    "detect_symptom_family",
    "plan_deepen",
    "reason",
]
