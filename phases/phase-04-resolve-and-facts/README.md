# Phase 4 — `resolve_references` + FactExtractor (math profile)

> **Depends on:** Phase 3 (LLM wiring) — PASSED 2026-07-14
> **Unlocks:** Phase 5 (clarification routing on low-confidence hints)

## Goal

Structured session memory. Tool evidence becomes persistent `facts` and
`active_subjects`; references like "that" / "the first result" resolve to
concrete entities with confidence scores **before** the LLM runs. This is the
production memory system for "which pod failed?" → "memory of *this pod*?" —
validated here on math results.

## In scope

| Component | File | Notes |
|-----------|------|-------|
| FactExtractor contract | `app/agent/fact_extractor.py` | `extract(evidence, turn) -> (facts, entities)` Protocol |
| Math profile | same file (`MathFactExtractor`) | successful result → `result` entity + `computed_by` fact |
| Memory merge | same file (`apply_memory`) | newest-first subjects, dedupe on (type, name), caps: `FACTS_MAX=100`, `ACTIVE_SUBJECTS_MAX=10` |
| `resolve_references` node | `app/agent/nodes/resolve_references.py` | rules-first, no LLM; runs between `load_session` and `select_tools` in both modes |
| Extraction hook | `app/agent/nodes/save_session.py` | extractor runs on `evidence_this_turn` before run-scope reset |
| Memory prompt | `app/agent/nodes/agent_think.py` | "Session memory" system message: last 10 facts + this turn's hints |
| Config | `app/config.py` | `FACT_EXTRACTOR_PROFILE`, `RESOLUTION_CONFIDENCE_THRESHOLD=0.6`, memory caps |

The last node stub (`_stubs.py`) was deleted — all seven core graph nodes are
now real.

## Resolution rules (Phase 4)

| Question pattern | Hint | Confidence |
|------------------|------|------------|
| No reference words | none (nothing to resolve) | 1.0 |
| "that / this / it / last / previous" | most recent subject | 0.9 |
| "first" | earliest subject (min `last_mentioned_turn`) | 0.9 |
| "other" with ≥2 subjects | second-most-recent + current | 0.5 / 0.4 |
| Reference words but no memory | none | 0.3 |

Confidence below 0.6 does **not** yet change routing — Phase 5 adds the
clarification path on exactly these low-confidence cases.

## Out of scope

- Clarification routing (Phase 5) — low confidence just flows to the LLM.
- SSE API (Phase 6), OCP profile for extractor/resolver (Phase 7).
- LLM-assisted resolution — rules only, per architecture ("hints not truth").

## Gate B demo (live-validated)

```
T1  what is 5 plus 3?            → 8      (fact stored: result 8)
T2  subtract 2 from that         → 6      (hint: "that" = 8, conf 0.9)
T3  add 10 to the first result   → 18     (hint: "first" = 8, not 6!)
```

Turn 3 is the proof: raw chat history would tempt the model toward the latest
result (6); the `ordinal_first` hint pins it to 8.
