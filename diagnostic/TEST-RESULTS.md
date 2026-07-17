# Diagnostic phase status (D01–D07)

| Phase | Status | Notes |
|-------|--------|-------|
| D01 | PASSED | Contracts + fixtures |
| D02 | PASSED | Offline `diagnose()` |
| D03 | PASSED | Shadow mode in graph |
| D04 | PASSED | Engine-controlled gather |
| D05 | PASSED | Verdict binding (`full`) |
| D06 | PASSED | Dashboard investigate seed |
| D07 | PASSED | Scope filter + ≥12 causes |

**Full suite:** 224 passed (2026-07-16)

**UI test mode:** set `DIAGNOSTIC_ENGINE_MODE=full` in `.env`, rebuild agent.
Default code default remains `off` when env unset.
