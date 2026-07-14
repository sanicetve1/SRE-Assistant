# Phase 5 — Benchmarks

Clarification turns are the cheapest turns in the system: pure rules,
no LLM, no tools.

| Metric | Target | Measured (2026-07-14) |
|--------|--------|-----------------------|
| Test suite (56 tests) | < 5 s | 0.75–0.90 s |
| Clarification turn end-to-end | < 100 ms | ~1 ms of node time (log timestamps 12,376 → 12,377) |
| Clarification turn LLM cost | $0 | $0 — `agent_think` never reached |
| Normal turns | unchanged from Phase 4 | ~2.5–3 s |
