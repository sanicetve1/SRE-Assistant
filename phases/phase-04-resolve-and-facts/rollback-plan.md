# Phase 4 — Rollback plan

## What to remove

| Item | Action |
|------|--------|
| `app/agent/fact_extractor.py` | delete |
| `app/agent/nodes/resolve_references.py` | delete (restore `_stubs.py` if desired) |
| `app/agent/graph.py` | remove `resolve_references` node + edge; `make_save_session(store)` without extractor |
| `app/agent/nodes/save_session.py` | remove extraction block |
| `app/agent/nodes/agent_think.py` | remove `_memory_message` |
| `app/config.py` | remove Phase 4 vars |
| `tests/phase04/` | delete |

## Data safety

- No schema bump: `facts`, `active_subjects`, `resolution_hints` have existed
  in `AgentState` since Phase 1 (empty until now). Sessions written during
  Phase 4 simply carry populated lists that earlier code ignores.
- Rolling back loses accumulated memory behavior but breaks no stored session.

## Verification after rollback

```powershell
.\.venv\Scripts\python -m pytest tests/phase01 tests/phase02 tests/phase03 -q   # 37 passed
```
