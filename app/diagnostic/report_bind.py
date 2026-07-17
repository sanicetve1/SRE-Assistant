"""Apply complete Diagnosis to the user-facing OCP report (D05 full mode)."""

from __future__ import annotations

import re

from app.diagnostic.types import Diagnosis

_OPS_SECTION = re.compile(
    r"(##\s*Operator actions\b.*?)(?=\n##\s|\Z)",
    re.I | re.S,
)
_FINDING_SECTION = re.compile(
    r"(##\s*Finding\b.*?)(?=\n##\s|\Z)",
    re.I | re.S,
)


def apply_diagnosis_report(answer: str, diagnosis: Diagnosis) -> str:
    """Rewrite Finding + Operator actions from engine verdict; keep other sections."""
    finding = (
        f"## Finding\n{diagnosis.summary}\n\n"
        f"_Engine: `{diagnosis.root_cause}` "
        f"(confidence {diagnosis.confidence:.2f}"
        f"{f', hop={diagnosis.failing_hop}' if diagnosis.failing_hop else ''})._\n"
    )
    if _FINDING_SECTION.search(answer or ""):
        text = _FINDING_SECTION.sub(finding.strip() + "\n\n", answer, count=1)
    else:
        text = finding + "\n" + (answer or "")

    ops_lines = ["## Operator actions"]
    if diagnosis.operator_actions:
        for i, act in enumerate(diagnosis.operator_actions, 1):
            ops_lines.append(f"{i}. {act.action}: `{act.command}` — {act.reason}")
    else:
        ops_lines.append(
            "None — investigation complete with read-only tools "
            f"(cause `{diagnosis.root_cause}`)."
        )
    ops_block = "\n".join(ops_lines) + "\n"

    if _OPS_SECTION.search(text):
        text = _OPS_SECTION.sub(ops_block + "\n", text, count=1)
    else:
        # Insert before Risk if present
        if re.search(r"##\s*Risk\b", text, re.I):
            text = re.sub(
                r"(##\s*Risk\b)",
                ops_block + r"\n\1",
                text,
                count=1,
                flags=re.I,
            )
        else:
            text = text.rstrip() + "\n\n" + ops_block

    return text
