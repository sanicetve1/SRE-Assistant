# Phase 4 — Test case specifications

Continues numbering from Phase 3 (TC-17..TC-22).

| ID | File | What it proves |
|----|------|----------------|
| TC-23 | `test_fact_extractor.py` | MathFactExtractor turns successful evidence into a `result` entity + `computed_by` fact; failed evidence produces nothing |
| TC-24 | `test_fact_extractor.py` | `apply_memory`: subjects newest-first, duplicate values deduped and moved to front with updated turn, `FACTS_MAX`/`ACTIVE_SUBJECTS_MAX` enforced FIFO |
| TC-25 | `test_resolve_references.py` | Resolution rules and confidences: none=1.0, that/it=0.9 (newest), first=0.9 (earliest), other=0.5 (ambiguous, 2 hints), no-memory=0.3 |
| TC-26 | `test_graph_phase4.py` | End-to-end: facts accumulate across turns; the LLM's prompt contains the Session memory block with fact + hint; "first result" pins the earliest subject; memory survives a fresh SQLite connection |
| TC-27 | `test_graph_phase4.py` | Deterministic (no-key) mode also extracts facts — extraction lives in `save_session`, not the LLM path |

Total: 13 test functions (50 with Phases 1–3).

## Run

```powershell
.\.venv\Scripts\python -m pytest tests/phase04 -v
```

Or the **Tests** tab in the dev UI.
