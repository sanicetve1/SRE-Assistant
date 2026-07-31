# E2 — Load-path hardening for 100+

## Scope

Keep summary/list scans cheap for healthy apps; document production cache defaults.

## Implementation Tasks

1. Document prod recommendation: `DASHBOARD_SCAN_INTERVAL_SEC > 0` (default stays `0` for local).
2. Skip heavy enrichment (startup triage / log tails) for `overall_status == "pass"` on light/summary builds.
3. Full enrich remains for fail/warn and for card/detail/refresh paths.
4. Regression: namespace filter is part of cache key / API query.

## Pass Criteria

- Healthy apps lack heavy enrichment on light scan; failing apps still enriched.
- Cache hit serves summary without re-scan when TTL fresh.
- Synthetic 100-app summary list remains lightweight (size assertion).

## Budget note (100 apps)

For a dense namespace (~100 apps), first paint should use cache (`DASHBOARD_SCAN_INTERVAL_SEC > 0`) and the compact table + `view=summary`. Full enrichment DOM and log tails must not run for every healthy row on list load. Target: summary response stays dominated by list fields (name/status/reason), not hop/enrichment blobs — verified by E0/E2 size tests rather than a hard CI wall-clock gate.

## Real Test Cases

- `TC-E2-01`: Light scan skips enrichment for pass apps.
- `TC-E2-02`: Fail/warn apps still receive enrichment when enabled.
- `TC-E2-03`: Cache hit path for summary (no second scan).
- `TC-E2-04`: 100 synthetic summary items serialize without enrichment keys.

## Rollback

- Light flag unused when clients request full view; enrichment behavior matches pre-E2 for cards.
