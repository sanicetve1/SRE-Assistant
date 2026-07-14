# Phase 3 — Rollback plan

The deterministic Phase 2 graph still exists as the no-key fallback, so the
cheapest rollback is **configuration only**: remove `OPENAI_API_KEY` from
`.env` and recreate the container — the agent reverts to Phase 2 behavior
with zero code changes.

## Full code rollback (if needed)

| Item | Action |
|------|--------|
| `app/agent/llm.py`, `app/agent/prompts.py` | delete |
| `app/agent/nodes/agent_think.py`, `format_answer.py` | delete |
| `app/agent/graph.py` | remove LLM branch; keep deterministic wiring only |
| `app/agent/nodes/run_tools.py` | drop `compose_answer` param (always True) |
| `app/agent/orchestrator.py` | drop `llm` param |
| `app/config.py` | remove LLM vars + dotenv load |
| `tests/phase03/` | delete; remove `no_real_llm` fixture from conftest |
| `requirements.txt` | remove `langchain-openai`, `python-dotenv` |
| `app/web/server.py` / `index.html` | remove `/api/info` + badge logic |

## Data safety

- No state schema change (`schema_version` still 1). Sessions written in LLM
  mode contain ordinary user/assistant messages — fully compatible with the
  Phase 2 graph.

## Verification after rollback

```powershell
.\.venv\Scripts\python -m pytest tests/phase01 tests/phase02 -q   # 30 passed
```
