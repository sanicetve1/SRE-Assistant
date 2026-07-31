# Phase 8 — Production Runtime Lite Build Order

Ship 80% of the original Phase 8 value for ~30% of the effort.

**Do not change:** AppFlowScanner hop logic, deterministic diagnosis, enrichment builders (except when-to-call), LangGraph, API response shapes, dashboard UI.

**Only change:** how data is collected, cached, refreshed, and served.

## P8.0 — Guardrails

- Feature flag `ENABLE_CACHE_FIRST_RUNTIME` (default **off**).
- Document config; keep existing behavior when flag is off.

## P8.1 — Cache interface + namespace model

- `CacheProvider` + in-memory provider.
- Namespace-isolated entries (`summary` / `full_report` / `last_updated`).
- Preserve `app_flows_cache` shim API for existing callers/tests.

## P8.2 — Cache-first GET

- Normal GET reads cache.
- Stale → return last good + enqueue background refresh.
- Cold miss → one sync warm so UI is not empty.
- No full namespace scan on every dashboard refresh when warm.

## P8.3 — Per-namespace background scheduler

- One logical worker per watched namespace; configurable interval.
- Dedupe in-flight scans; isolate failures.
- Still calls existing `AppFlowScanner`.

## P8.4 — Smart enrichment policy

- Healthy (`pass`): skip enrichment.
- `warn` / `degraded`: enrichment without expensive log tails.
- `fail`: full enrichment.
- Only controls **when** enrichment/logs run.

## P8.5 — Refresh + runtime metrics

- `GET /api/runtime`
- `POST /api/runtime/refresh`
- `POST /api/runtime/refresh/{namespace}`
- `POST /api/runtime/refresh/{namespace}/{application}`
- Existing `/api/apps/scan*` remain as aliases.

## Explicitly deferred

Redis, distributed locks, watches, true incremental scan, circuit breakers, priority queues.
