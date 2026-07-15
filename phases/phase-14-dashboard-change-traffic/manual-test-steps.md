# Phase 14 — Manual test steps

## Prerequisites

- Phase 13 complete
- `DASHBOARD_PROBE_ROUTES=true` in `.env` (or query `?probe=true`)
- Sandbox flows deployed

## Steps

1. Open **Dashboard → Apps** with probe enabled
2. `flow-healthy` — **Route traffic** hop shows pass (HTTP 200)
3. `flow-degraded` — **Route traffic** warn (mixed 200/500); Pods hop still pass
4. `flow-broken` — change context shows deployment revision / image; no traffic pass
5. Confirm dashboard refresh completes within ~15s (probe bounded)

## API

```powershell
Invoke-RestMethod "http://localhost:8000/api/apps/flows?probe=true&filter=demo"
```
