# AD0 — Contracts + Feature Flags

## Scope

Introduce configuration and data contracts for agentic deep diagnosis without changing runtime behavior.

## Implementation Tasks

1. Add `.env` parsing for `DASHBOARD_AGENTIC_*` keys.
2. Add app-card schema placeholders for:
   - agentic job status
   - agentic findings
   - agentic timestamps/metadata
3. Keep the integration path disabled by default.
4. Add config validation bounds (non-negative timeouts, min/max ranges).

## Pass Criteria

- App boots with and without any `DASHBOARD_AGENTIC_*` env vars set.
- Default behavior remains unchanged when `DASHBOARD_AGENTIC_DIAG=false`.
- Invalid env values fail fast with clear error or clean fallback defaults.

## Real Test Cases

- `TC-AD0-01`: Start server with no new env vars -> startup succeeds.
- `TC-AD0-02`: Set `DASHBOARD_AGENTIC_DIAG=false` -> dashboard payload does not include active agentic execution.
- `TC-AD0-03`: Set invalid `DASHBOARD_AGENTIC_APP_MAX_TIME_SEC=-1` -> validation error/fallback path verified.
- `TC-AD0-04`: Set `DASHBOARD_AGENTIC_DIAG=true` but no queue wiring yet -> system remains stable, no crashes.

## Rollback

- Flip `DASHBOARD_AGENTIC_DIAG=false` (master kill switch).
