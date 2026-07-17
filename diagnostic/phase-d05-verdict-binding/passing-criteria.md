# D05 — Passing criteria

- [ ] Mode `full` + complete Diagnosis → suggested_actions ⊆ diagnosis.operator_actions
- [ ] Mode `full` + complete → prompt/context includes root_cause id for LLM (unit or integration)
- [ ] Mode `full` + inconclusive → legacy `build_suggested_actions` used
- [ ] Mode `gather` → suggestions still legacy
- [ ] Mode `off` → bit-identical legacy path
- [ ] Wrong-kind scale regression covered (STS vs Deploy)
- [ ] Full suite green default `off`
