# DD1 — Test results

| Date | Command | Result |
|------|---------|--------|
| 2026-07-17 | `pytest tests/dashboard_diagnosis/dd1 -q` | **12 passed** |
| 2026-07-17 | `pytest -q` (full suite) | **236 passed, 14 skipped** |

Default `DASHBOARD_DIAGNOSIS=false`. No frontend/cache/LLM in this phase.
Full suite unchanged with flag off (14 skipped = DD2/DD3/DD4 skeletons).
