# DD4 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-DD4-01 | Flag off | no LLM calls from dashboard path |
| TC-DD4-02 | `complete` app | not eligible; LLM not called |
| TC-DD4-03 | `inconclusive` app, flag on | LLM called once, narrative attached |
| TC-DD4-04 | More inconclusive than cap | only cap-many LLM calls |
| TC-DD4-05 | LLM raises / times out | app keeps deterministic `inconclusive` |
| TC-DD4-06 | LLM-derived result | flagged `llm_derived: true` |
