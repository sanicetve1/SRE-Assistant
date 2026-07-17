# D06 — Rollback plan

| Change | Rollback |
|--------|----------|
| Structured seed field | Stop sending; prose path remains |
| from_app_flow bugs | Disable seed via env `DIAGNOSTIC_USE_DASHBOARD_SEED=false` |

Engine without seed = D04/D05 evidence-only path.
