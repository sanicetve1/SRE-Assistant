# Phase 5 — Rollback plan

Phase 5 is three small diffs; rollback restores Phase 4 behavior (the LLM
guesses on ambiguous references instead of asking).

## What to revert

| Item | Action |
|------|--------|
| `app/agent/nodes/resolve_references.py` | remove the `status="clarifying"` block (keep hints/confidence) |
| `app/agent/graph.py` | replace the conditional edge with a plain `resolve_references → select_tools` edge; move `format_answer` back to LLM-mode only |
| `app/agent/nodes/format_answer.py` | remove `_clarification_question` and the `status == "clarifying"` branch |
| `tests/phase05/` | delete |

## Data safety

- No schema change. `status` is run-scoped and reset every turn; sessions
  containing clarification questions in `messages_recent` are ordinary
  messages to older code.

## Verification after rollback

```powershell
.\.venv\Scripts\python -m pytest tests/phase01 tests/phase02 tests/phase03 tests/phase04 -q   # 50 passed
```
