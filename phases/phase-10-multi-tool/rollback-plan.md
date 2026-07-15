# Phase 10 — Rollback plan

Phase 10 is prompt + `agent_think` memory only.

## What to revert

| Item | Action |
|------|--------|
| `app/agent/playbook_hints.py` | delete |
| `app/agent/prompts.py` | remove Investigation depth bullets |
| `app/agent/nodes/agent_think.py` | remove `_playbook_hint_message` and injection |
| `tests/phase10/` | delete |
| `phases/phase-10-multi-tool/` | delete |

## Verification after rollback

```powershell
.\.venv\Scripts\python -m pytest tests -q   # 113 passed (phase10 removed)
```

Phase 9 playbooks and all prior phases remain functional.
