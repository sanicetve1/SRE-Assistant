# Phase 3 — Test results log

## Run 1 — 2026-07-14 (local venv, Windows)

- Command: `.\.venv\Scripts\python -m pytest tests -q`
- Result: **37 passed** in 0.51s (10 phase01 + 20 phase02 + 7 phase03)
- No OpenAI calls made (FakeLLM + key-blanking fixture).

## Run 2 — 2026-07-14 (Docker, real key present in .env)

- Image: `ocp-agent:phase3`
- Triggered via dev UI test endpoint, suite=all
- Result: **37 passed** in 0.40s — key-blanking fixture confirmed effective.

## Live LLM validation — 2026-07-14 (Docker, gpt-4o-mini)

| Check | Result |
|-------|--------|
| `/api/info` | `mode=llm model=gpt-4o-mini` |
| **Gate: "what is 5 plus 3?"** | "5 plus 3 is 8." — logs show `agent_think: requested ['mock-math:add']` → `run_tools ok=True` → `ready to answer` |
| "what is 12 minus 7?" | "12 minus 7 is 5." via `mock-math:subtract` (log-verified) |
| Follow-up "now subtract 2 from that result" | "Subtracting 2 from 8 gives you 6." — chat-history context worked |
| Greeting "hello, what can you do?" | Direct answer, no tool calls |
| Session turn_count | Incremented 1 → 2 → 3 on same thread |

## Verdict

**PHASE 3 PASSED — 2026-07-14**
