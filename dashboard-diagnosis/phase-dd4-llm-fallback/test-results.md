# DD4 — Test results

| Date | Command | Result |
|------|---------|--------|
| 2026-07-17 | `pytest tests/dashboard_diagnosis/dd4 -q` | **7 passed** (LLM mocked) |
| 2026-07-17 | `pytest -q` (full suite) | **252 passed** |

Default `DASHBOARD_LLM_FALLBACK=false` (no LLM from dashboard path). Fallback
runs only inside the background scheduled scan, capped at
`DASHBOARD_LLM_FALLBACK_MAX_APPS` (default 3), and degrades to the deterministic
verdict on any error.
