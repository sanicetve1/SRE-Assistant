# Phase 3 — Benchmarks

First phase with network latency and per-turn cost.

| Metric | Target | Measured (2026-07-14, gpt-4o-mini) |
|--------|--------|------------------------------------|
| Test suite (37 tests, FakeLLM) | < 5 s | 0.40–0.51 s |
| LLM turn, 1 tool round (2 model calls) | < 10 s | ~2.5 s (log timestamps: think 1.5s + tool <10ms + think 1.0s) |
| LLM turn, no tools | < 5 s | ~1–2 s |
| Test-suite API cost | $0 | $0 (FakeLLM only) |
| Cost per math turn | — | 2 short gpt-4o-mini calls (well under $0.001) |

Notes:

- `MAX_TOOL_ITERATIONS=10` bounds worst-case cost per user message.
- `temperature=0`, `timeout=60s`, `max_retries=2` set on the client.
