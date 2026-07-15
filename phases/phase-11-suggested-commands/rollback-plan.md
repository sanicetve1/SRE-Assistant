# Phase 11 — Rollback plan

## What to revert

| Item | Action |
|------|--------|
| `app/agent/suggested_actions.py` | delete |
| `app/agent/state.py` | remove `SuggestedAction` + `suggested_actions` field |
| `app/agent/nodes/format_answer.py` | remove `build_suggested_actions` call |
| `app/web/events.py` | answer payload text-only (optional keep empty array) |
| `app/web/server.py` | remove `suggested_actions` from JSON response |
| `app/web/static/index.html` | remove copy UI |
| `tests/phase11/` | delete |

## Verification

```powershell
.\.venv\Scripts\python -m pytest tests -q   # 122 passed without phase11
```

Phases 9–10 playbooks and multi-tool hints remain.
