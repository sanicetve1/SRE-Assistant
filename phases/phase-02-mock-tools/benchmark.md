# Phase 2 — Benchmarks

Still no LLM, so everything must remain effectively instant.

| Metric | Target | Measured (2026-07-14) |
|--------|--------|-----------------------|
| Full test suite (30 tests) | < 5 s | 0.39–0.45 s |
| One tool turn end-to-end (graph invoke) | < 100 ms | well under (suite of 30 in <0.5 s) |
| `POST /api/chat` round-trip (Docker, localhost) | < 500 ms | sub-second incl. HTTP overhead |
| Docker image size | < 500 MB | ~330 MB (python:3.12-slim + deps) |
| New Python dependencies | tool layer: 0, UI: 2 | fastapi, uvicorn only |

Notes:

- Tool execution is in-process; no network hops until MCP arrives in Phase 7.
- The `/api/tests` endpoint spawns pytest as a subprocess; its latency (~1–3 s) is
  dominated by pytest startup, not the agent.
