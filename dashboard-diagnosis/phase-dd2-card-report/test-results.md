# DD2 — Test results

| Date | Command / check | Result |
|------|-----------------|--------|
| 2026-07-17 | `pytest tests/dashboard_diagnosis/dd2 -q` (served-HTML markers) | **1 passed** |
| 2026-07-17 | Image rebuild + container recreate | **built + running** |
| 2026-07-17 | Live `/api/apps/flows` returns per-app `diagnosis` | 5 apps: 4 `complete` (scaled_to_zero), 1 `needs_probe` |

First end-to-end UI-testable point of the track. Open http://localhost:8000/ and
hard-refresh (Ctrl+F5): failing cards show root cause + confidence + remediation
plan; `needs_probe`/`inconclusive` cards show the Investigate CTA.
