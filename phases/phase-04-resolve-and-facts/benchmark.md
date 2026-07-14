# Phase 4 — Benchmarks

`resolve_references` and the FactExtractor are pure Python rules — the phase
adds no LLM calls and no measurable latency.

| Metric | Target | Measured (2026-07-14) |
|--------|--------|-----------------------|
| Test suite (50 tests) | < 5 s | 0.48–0.71 s |
| `resolve_references` per turn | < 1 ms | log timestamps show sub-ms |
| Fact extraction per turn | < 1 ms | sub-ms |
| LLM turn incl. memory prompt | same as Phase 3 (< 10 s) | ~2.5–3 s |
| Prompt growth | bounded | max 10 facts in memory block; caps FACTS_MAX=100, ACTIVE_SUBJECTS_MAX=10 |
| Extra API cost | $0 | hints/facts are prompt text within existing calls |
