# Phase 9 — Rollback plan

Phase 9 is additive rules on top of Phase 8 formatting — no graph or API surgery.

## What to revert

| Item | Action |
|------|--------|
| `app/agent/playbooks.py` | delete |
| `app/agent/report_format.py` | remove `facts_for_playbooks`, `apply_playbook_suggestions` |
| `app/agent/nodes/format_answer.py` | remove playbook hook (3 calls) |
| `app/agent/fact_extractor.py` | remove `_pod_symptom`, `_symptom_severity`, symptom/severity emission |
| `tests/phase07/fake_mcp.py` | remove Phase 9 fixtures if not needed by Phase 7 |
| `tests/phase09/` | delete |
| `phases/phase-09-playbooks/` | delete |

## Verification after rollback

```powershell
.\.venv\Scripts\python -m pytest tests -q   # 93 passed (phase09 removed)
```

Phase 8 structured reports and all prior phases remain functional.

## Partial rollback

To disable playbooks without removing symptom facts:

- Remove only the `format_answer` hook and `apply_playbook_suggestions`.
- Symptom facts remain in session memory for Phase 10.
