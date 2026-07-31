# P8 — Production Runtime Lite

## Goal

Cache-first serving + per-namespace background refresh without changing diagnosis, enrichment builders, API shapes, or the dashboard UI.

## Flags

| Flag | Default | Meaning |
|------|---------|---------|
| `ENABLE_CACHE_FIRST_RUNTIME` | false | GET serves cache; scheduler refreshes namespaces |
| `RUNTIME_SCAN_INTERVAL_SEC` | 30 | Interval when `DASHBOARD_SCAN_INTERVAL_SEC` is 0 |
| `RUNTIME_MAX_NAMESPACE_WORKERS` | 4 | Concurrent namespace scans |
| `ENABLE_SMART_ENRICHMENT` | false | Skip enrichment for healthy; skip log tails for warn/degraded |

## Modules

- `app/runtime/cache_provider.py` — provider protocol
- `app/runtime/memory_provider.py` — in-memory provider
- `app/runtime/namespace_cache.py` — namespace-isolated report store
- `app/runtime/scheduler.py` — per-NS background workers + dedupe
- `app/runtime/service.py` — cache-first get + scan helpers
- `app/runtime/metrics.py` — hit/miss/scan metrics
- `app/scanner/app_flows_cache.py` — compatibility shim (unchanged callers)

## New endpoints

- `GET /api/runtime`
- `POST /api/runtime/refresh`
- `POST /api/runtime/refresh/{namespace}`
- `POST /api/runtime/refresh/{namespace}/{application}`

Existing `/api/apps/flows` and `/api/apps/scan*` remain.

## Pass criteria

- Flag off → prior behavior.
- Flag on → warm GET does not re-scan; stale returns last good + enqueues refresh.
- Scheduler refreshes `WATCH_NAMESPACES` independently with dedupe.
- Smart enrichment reduces log/API cost for healthy/warn apps when enabled.
- Diagnosis / hop logic / UI unchanged.
