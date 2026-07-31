# E0 — Scale contracts & summary API

## Scope

Introduce lightweight list contracts and API views without changing the default full flows payload.

## Implementation Tasks

1. Add `AppListItem` and `AppFlowsSummaryReport` schemas.
2. Project full `AppFlowReport` dicts → summary items (`top_reason`, `failing_hop`, agentic `job_status` only).
3. Support `GET /api/apps/flows?view=summary` (default `view=full`).
4. Add `GET /api/apps/flows/app` for one full app from cache (scan-one if missing).

## Pass Criteria

- Summary payload is much smaller than full for multi-app fixtures.
- Omitting `view` (or `view=full`) returns the existing full report shape.
- Detail endpoint returns enrichment/hops when present in cache.

## Real Test Cases

- `TC-E0-01`: `view=summary` apps lack `hops` / `enrichment` / full `diagnosis`.
- `TC-E0-02`: Default flows response still includes full app fields.
- `TC-E0-03`: Summary JSON size &lt; full JSON size for same multi-app report.
- `TC-E0-04`: `GET /api/apps/flows/app` returns one full app from cache.

## Rollback

- Clients omit `view` or use `view=full`; summary code path unused.
