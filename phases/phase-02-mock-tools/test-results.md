# Phase 2 — Test results log

## Run 1 — 2026-07-14 (local venv, Windows)

- Command: `.\.venv\Scripts\python -m pytest tests -q`
- Result: **30 passed** in 0.45s (10 phase01 + 20 phase02)
- Regressions: none — all Phase 1 tests green after graph rewiring.

## Run 2 — 2026-07-14 (Docker, python:3.12-slim)

- Image: `ocp-agent:phase2`
- Triggered via dev UI test endpoint (`POST /api/tests`, suite=all)
- Result: **30 passed** in 0.39s, exit code 0

## Functional verification — 2026-07-14 (Docker)

| Check | Result |
|-------|--------|
| `GET /` returns UI | HTTP 200 |
| `POST /api/chat` "add 5 3" | "add(5, 3) = 8", turn_count 1 |
| Same thread, "subtract 10 4" | "subtract(10, 4) = 6", turn_count 2 (session persisted) |
| `GET /api/tools` | `mock-math:add` and `mock-math:subtract`, both `allowed`, category `read` |
| `POST /api/tests` suite=all | passed=true, exit 0, "30 passed" |

## Verdict

**PHASE 2 PASSED — 2026-07-14**
