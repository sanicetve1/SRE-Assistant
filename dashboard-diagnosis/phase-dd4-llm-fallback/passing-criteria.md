# DD4 — Passing criteria

- [ ] Only `inconclusive` apps are eligible for LLM fallback
- [ ] `DASHBOARD_LLM_FALLBACK` defaults to `false`; off = zero LLM calls from dashboard
- [ ] Max-apps-per-scan cap enforced
- [ ] Per-call timeout enforced; failure degrades to deterministic `inconclusive`
- [ ] Fallback runs only in the background scan, never on the request path
- [ ] LLM-derived verdicts flagged (`llm_derived: true`) and badged in UI
- [ ] `pytest tests/dashboard_diagnosis/dd4` passes (LLM mocked)
- [ ] Full regression suite unchanged
