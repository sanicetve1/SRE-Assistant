# Phase 3 — LLM wiring (`agent_think` + `format_answer`)

> **Depends on:** Phase 2 (mock tools + policy) — PASSED 2026-07-14
> **Unlocks:** Phase 4 (`resolve_references` + FactExtractor)

## Goal

Replace the deterministic `parse_command` stand-in with a real LLM reasoning
loop: the model decides which tools to call, sees the results, and composes
the answer. Gate criterion: **"what is 5 plus 3?" returns 8 via a tool call.**

## In scope

| Component | File | Notes |
|-----------|------|-------|
| LLM factory | `app/agent/llm.py` | `ChatOpenAI` from env; tool-name sanitization (`:` → `__` for OpenAI) |
| System prompt | `app/agent/prompts.py` | Forces tool use for arithmetic; one place to swap for OCP profile |
| `agent_think` node | `app/agent/nodes/agent_think.py` | One LLM turn; sees history + question + this turn's tool exchange |
| `format_answer` node | `app/agent/nodes/format_answer.py` | Pass-through + iteration-cap fallback (clarification arrives Phase 5) |
| Loop routing | `app/agent/graph.py` | `agent_think` ⇄ `run_tools` conditional edges, capped at `MAX_TOOL_ITERATIONS` (default 10) |
| Mode fallback | `app/agent/graph.py` | No API key → deterministic Phase 2 graph still works |
| Config | `.env`, `app/config.py` | `OPENAI_API_KEY`, `LLM_MODEL`, `LLM_API_BASE`, `MAX_TOOL_ITERATIONS`; `.env` loaded via python-dotenv |
| UI | `/api/info` + mode badge | Shows "LLM: gpt-4o-mini" or "Phase 2 fallback — no API key" |

## Graph (LLM mode)

```
load_session → select_tools → agent_think ⇄ run_tools
                                   ↓ (ready or max iterations)
                              format_answer → save_session
```

`run_tools` is unchanged except it no longer composes the final answer in LLM
mode (`compose_answer=False`) — the model does that after seeing evidence.

## Key decisions

- **Tests never call OpenAI.** An autouse fixture blanks the API key; Phase 3
  tests inject a scripted `FakeLLM` that mimics `bind_tools`/`ainvoke`. The
  full suite runs free and offline even with a real key in `.env`.
- **Tool-name sanitization.** OpenAI rejects `:` in function names, so
  `mock-math:add` is bound as `mock-math__add` and mapped back on the way in.
  Unknown names from the model fall through to the policy engine → denied.
- **Evidence replay.** Each think iteration reconstructs the turn's tool
  exchange as AIMessage(tool_calls)/ToolMessage pairs from
  `evidence_this_turn`, so the loop is stateless between iterations.

## Out of scope

- `resolve_references`, FactExtractor, entity memory (Phase 4) — pronoun
  follow-ups work only as well as raw chat history allows.
- Clarification path (Phase 5), SSE streaming (Phase 6), OCP tools (Phase 7).
- LLM-composed `format_answer` — currently pass-through; revisit with Phase 5.

## Run it

```powershell
# .env must contain a real OPENAI_API_KEY (gitignored)
docker compose up -d --build
# open http://localhost:8000 — badge should read "Phase 3 — LLM: gpt-4o-mini"
```

Without a key the same build serves the Phase 2 deterministic graph.
