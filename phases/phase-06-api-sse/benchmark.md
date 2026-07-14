# Phase 6 — Benchmarks

| Metric | Target | Measured (2026-07-14) |
|--------|--------|-----------------------|
| Test suite (67 tests) | < 5 s | 1.16s local |
| SSE first event latency | < 500 ms after POST | dominated by first graph node (load_session) |
| Total stream duration | same as Phase 5 turn | LLM turns ~2–3 s; clarification ~1 ms |
| Extra cost vs Phase 5 | $0 | same LLM calls; streaming is transport only |
