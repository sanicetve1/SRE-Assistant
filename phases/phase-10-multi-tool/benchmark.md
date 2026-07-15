# Phase 10 — Benchmark

No extra LLM calls by design — hints only appear on `agent_think` iterations
after tool evidence exists (typically iteration 2+).

| Metric | Expected |
|--------|----------|
| `format_playbook_hint_block` | < 1 ms |
| Test suite total | ~1.3s for 122 tests |
| Typical investigation turn | 2–3 `agent_think` rounds, 2–3 tools |
