# DD3 — Passing criteria

- [ ] In-memory cache stores last `AppFlowsReport` + `generated_at`
- [ ] Single-flight lock prevents concurrent scans
- [ ] `/api/apps/flows` serves cache when fresh; `?refresh=true` bypasses
- [ ] Background scan runs on `DASHBOARD_SCAN_INTERVAL_SEC`; `0` disables it
- [ ] Background scan skips and keeps last cache when cluster unreachable
- [ ] `POST /api/apps/scan` forces a re-scan and updates cache
- [ ] Frontend shows "Run check now" + last/next-checked timestamps
- [ ] With interval `0`, behavior identical to today
- [ ] `pytest tests/dashboard_diagnosis/dd3` passes
- [ ] Full regression suite unchanged
