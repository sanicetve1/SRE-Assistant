# DD3 — Test results

| Date | Command | Result |
|------|---------|--------|
| 2026-07-17 | `pytest tests/dashboard_diagnosis/dd3 -q` | **8 passed** |

Default `DASHBOARD_SCAN_INTERVAL_SEC=0` (background scan disabled; each request
scans live = today's behavior). Frontend "Run check now" adds `refresh=true`.
