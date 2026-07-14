# Phase 1 — Benchmarks

Performance and size targets for the session foundation layer. Measure on a local Windows dev machine (reference environment).

---

## Latency targets

| Operation | Target | How to measure |
|-----------|--------|----------------|
| `SessionStore.load()` cold (first access) | < 50ms | `pytest` timing or `scripts/bench_phase1.py` |
| `SessionStore.save()` | < 50ms | Same |
| Full graph turn (`load_session` + `save_session`) | < 100ms | `scripts/run_phase1_turn.py` with timing wrapper |
| `pytest tests/phase01/` full suite | < 5s | `pytest --durations=10` |

**Pass:** all operations within target on 3 consecutive runs.

---

## Storage targets

| Metric | Target | How to measure |
|--------|--------|----------------|
| Checkpoint file size after 1 turn | < 10 KB | `ls -la data/checkpoints.db` or file properties |
| Checkpoint file size after 20 turns | < 500 KB | Run 20 turns via script; check file size |
| `messages_recent` entry size | No raw tool payloads | Inspect state JSON — messages are text only |

**Pass:** 20-turn checkpoint under 500 KB.

---

## Memory limits (correctness benchmarks)

| Limit | Config | Expected behavior |
|-------|--------|-------------------|
| `messages_recent` max | `MESSAGES_RECENT_MAX=20` | Length ≤ 20 after 21+ turns |
| `active_subjects` max | 10 (hardcoded per architecture) | Not exercised in Phase 1 — verified in Phase 4 |
| `facts` max per subject | 20 (hardcoded) | Not exercised in Phase 1 — verified in Phase 4 |

Phase 1 only benchmarks `messages_recent` truncation.

---

## Scalability notes (informational — not pass/fail)

| Scenario | Phase 1 expectation |
|----------|---------------------|
| 100 concurrent threads | Not tested — SQLite single-writer; Phase 1 is single-user dev |
| Production HA | Postgres checkpointer — Phase 6+ deployment concern |

---

## Benchmark run log

| Date | Machine | load ms | save ms | full turn ms | 20-turn size KB | Pass |
|------|---------|---------|---------|--------------|-----------------|------|
| Not yet run | | | | | | |

Update this table after implementation. Reference results in [test-results.md](test-results.md).

---

## Regression rule

If a later change to Phase 1 code causes:

- Full turn > 200ms, or
- 20-turn checkpoint > 1 MB

…investigate before merging. Session layer should stay lightweight.
