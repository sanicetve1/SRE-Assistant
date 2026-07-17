# DD3 — Rollback plan

| Change | Rollback |
|--------|----------|
| Background scheduled scan | Set `DASHBOARD_SCAN_INTERVAL_SEC=0` — task never starts |
| In-memory cache | Endpoint falls back to live scan when cache empty; remove cache module if needed |
| `POST /api/apps/scan` endpoint | Additive; remove route |
| "Run check now" button + timestamps | Frontend-only; remove block |

**Risk:** Low — with interval `0` there is no background task and `/api/apps/flows` scans live exactly as today.
