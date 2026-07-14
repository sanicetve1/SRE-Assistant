# Phase 2 — Rollback plan

Phase 2 is additive; Phase 1 behavior (echo + persistence) is preserved for
non-command messages, so rollback is rarely needed. If it is:

## What to remove

| Item | Action |
|------|--------|
| `app/tools/` (entire package) | delete |
| `app/agent/nodes/select_tools.py`, `parse_command.py`, `run_tools.py` | delete |
| `app/web/` (dev UI) | delete (optional — it has no coupling to the tool layer beyond `/api/tools`) |
| `tests/phase02/` | delete |
| `app/agent/graph.py` | restore Phase 1 wiring: `load_session → save_session` |
| `app/config.py` | remove `TOOL_PROVIDERS` |
| `app/agent/nodes/_stubs.py` | restore `select_tools` / `run_tools` stubs |
| `requirements.txt` | remove `fastapi`, `uvicorn` |
| `Dockerfile` / `docker-compose.yml` | restore `pytest` CMD, remove port 8000, retag `ocp-agent:phase1` |

## Data safety

- No state schema change was made (still `schema_version: 1`), so persisted
  sessions in the `ocp-agent-data` volume remain valid after rollback.
- Sessions created during Phase 2 contain tool answers in `messages_recent`;
  these are plain messages and harmless to Phase 1 code.

## Verification after rollback

```powershell
.\.venv\Scripts\python -m pytest tests/phase01 -v   # 10/10 expected
```
