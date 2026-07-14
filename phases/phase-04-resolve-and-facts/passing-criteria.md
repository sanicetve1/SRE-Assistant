# Phase 4 — Passing criteria

## Automated (pytest, FakeLLM, no API cost)

- [ ] Phases 1–3 unchanged: 37/37 still pass.
- [ ] Phase 4 suite passes: 13/13 (`tests/phase04/`).
- [ ] MathFactExtractor: success → fact + entity; failures skipped (TC-23).
- [ ] Memory merge: newest-first, dedupe on (type, name), FACTS_MAX and
      ACTIVE_SUBJECTS_MAX enforced FIFO (TC-24).
- [ ] Resolution rules: no-reference=1.0, that=0.9 newest, first=0.9 earliest,
      other=0.5 ambiguous, reference-without-memory=0.3 (TC-25).
- [ ] E2E: turn 2 LLM prompt contains the Session memory block with the turn-1
      fact and the 0.9 hint (TC-26).
- [ ] "the first result" hint points at the earliest subject, not the latest (TC-26).
- [ ] Facts/subjects survive a fresh SQLite connection (TC-26).
- [ ] Deterministic (no-key) mode extracts facts too (TC-27).

## Live validation (real key)

- [ ] Gate B three-turn conversation: 8 → 6 → **18** (turn 3 must use the
      FIRST result 8, not the latest 6).
- [ ] Logs show `resolve_references: 1 hint(s), confidence=0.90, top=result 8`
      on turns 2 and 3, and `save_session: extracted 1 fact(s)` each turn.
- [ ] State tab (dev UI): `active_subjects` newest-first, `facts` grows by one
      per computation.
- [ ] Full suite passes inside the container with the real key present.

## Non-functional

- [ ] `resolve_references` is pure rules — zero LLM calls, adds no latency.
- [ ] No state schema bump needed (fields existed since Phase 1).
