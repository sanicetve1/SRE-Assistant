# Phase 6 — Test results log

## Run 1 — 2026-07-14 (local venv, Windows)

- Command: `.\.venv\Scripts\python -m pytest tests -q`
- Result: **67 passed** in 1.16s (56 previous + 11 phase06)
- No regressions in Phases 1–5.

## Run 2 — 2026-07-14 (Docker)

- Image: `ocp-agent:phase6`
- Via dev UI test endpoint, suite=all
- Result: **67 passed** in 1.00s (1 deprecation warning from TestClient)

## Live SSE validation — 2026-07-14

- `POST /api/chat/stream` with `what is 5 plus 3?` — container logs confirm
  full graph run for thread `anonymous:p6-live`, turn 1 persisted.
- Python httpx parse of deterministic-style stream (`add 5 3` in LLM mode):
  events = `thinking`, `tool_call`, `evidence`, `thinking`, `answer`, `done`.
- Content-Type: `text/event-stream; charset=utf-8`.

## Verdict

**PHASE 6 PASSED — 2026-07-14**
