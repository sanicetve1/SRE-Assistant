# AD3 — Progressive App Card UX

## Scope

Display background deep-diagnosis status and findings progressively without blocking initial dashboard render.

## Implementation Tasks

1. Add app-card badges:
   - `deep check queued`
   - `deep check running`
   - `deep check complete`
   - `deep check timeout/error`
2. Add status polling or SSE stream for live updates.
3. Render compact findings section (top reason, evidence, suggested next read-only commands).
4. Keep deterministic verdict visible as primary signal.

## Pass Criteria

- Dashboard loads immediately with deterministic results.
- Status updates appear incrementally as jobs complete.
- No UI freeze while deep checks run.

## Real Test Cases

- `TC-AD3-01`: Page load with failed apps shows running state within 1s.
- `TC-AD3-02`: Completed job updates the matching card only.
- `TC-AD3-03`: Timeout job renders explicit timeout message and keeps deterministic data.
- `TC-AD3-04`: Refresh during running jobs cancels/invalidates stale statuses cleanly.

## Rollback

- Hide agentic panel when `DASHBOARD_AGENTIC_DIAG=false`.
