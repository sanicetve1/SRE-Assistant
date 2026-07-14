# Phase 6 — Rollback plan

Phase 6 is transport + UI only — the graph and agent logic are unchanged.

## What to revert

| Item | Action |
|------|--------|
| `app/web/events.py` | delete |
| `app/web/server.py` | remove `/api/chat/stream`, `_stream_turn`, `StreamChatRequest`; restore JSON-only chat |
| `app/web/static/index.html` | restore blocking `POST /api/chat` send(); remove SSE parser and `restoreHistory()` |
| `tests/phase06/` | delete |

## Verification after rollback

```powershell
.\.venv\Scripts\python -m pytest tests/phase01 tests/phase02 tests/phase03 tests/phase04 tests/phase05 -q   # 56 passed
```

Agent behavior (memory, clarification, tools) is unaffected.
