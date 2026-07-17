# Phase DD3 — Cache + scheduled scan + manual trigger

> **Status:** planned
> **Depends on:** DD2 (report renders on cards)
> **Unlocks:** DD4 LLM fallback (runs inside the background scan)
> **Flag:** `DASHBOARD_SCAN_INTERVAL_SEC` (default `0` = disabled)

## Goal

Make the dashboard populated instantly on launch and refresh on a schedule, so the (potentially heavier) diagnosis runs in the background and clients read a shared cached report. Add a manual "Run check now".

## Steps

| Step | Change | Target path | Notes |
|------|--------|-------------|-------|
| DD3.1 | In-memory cache + single-flight | `app/scanner/app_flows_cache.py` (new) | Store last `AppFlowsReport` + timestamp; lock to avoid concurrent scans |
| DD3.2 | Background scheduled scan | `app/web/server.py` `lifespan` | Interval `DASHBOARD_SCAN_INTERVAL_SEC`; skip when unreachable |
| DD3.3 | Manual trigger + UI | `app/web/server.py`, `index.html` | `POST /api/apps/scan` + "Run check now" button + last/next timestamps |

## Behavior

| Condition | `/api/apps/flows` returns |
|-----------|---------------------------|
| Cache fresh | cached report (fast) |
| `?refresh=true` | forces a new scan, updates cache |
| Interval `0` | no background scan; each request scans live (today's behavior) |
| Cluster unreachable during scheduled scan | keep last cache; log warning |

## Out of scope

- LLM (DD4)
- Persisting cache to disk (in-memory only for v1)

## Gate demo

1. With interval set, opening the dashboard reads a cached report immediately.
2. "Run check now" triggers a fresh scan and updates the timestamp.
3. Two concurrent loads do not launch two scans (single-flight).
4. With interval `0`, behavior is identical to today.

## Tests

`tests/dashboard_diagnosis/dd3/` — cache freshness, single-flight, manual trigger, unreachable-skip.
