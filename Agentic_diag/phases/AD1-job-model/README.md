# AD1 — Async Job Model (In-Memory)

## Scope

Create per-app background deep-diagnosis job orchestration with bounded lifecycle states.

## Job States

- `queued`
- `running`
- `complete`
- `error`
- `timeout`
- `cancelled`

## Implementation Tasks

1. Add in-memory job registry keyed by `{namespace, app, scan_id}`.
2. On dashboard scan completion, enqueue failed/warn apps only.
3. Add endpoints to query agentic status by namespace/scan.
4. Add stale-job pruning (`DASHBOARD_AGENTIC_QUEUE_TTL_SEC`).

## Pass Criteria

- Failed apps get queued; healthy apps do not.
- Jobs progress state correctly and are visible in API.
- Dashboard request path is non-blocking (returns before jobs finish).

## Real Test Cases

- `TC-AD1-01`: Namespace with 10 apps (3 fail, 7 pass) -> exactly 3 jobs queued.
- `TC-AD1-02`: Job state transitions `queued -> running -> complete`.
- `TC-AD1-03`: Simulated exception -> state `error` with error message.
- `TC-AD1-04`: Simulated hang beyond budget -> state `timeout`.
- `TC-AD1-05`: Refresh invalidates old scan jobs; new scan gets new job keys.

## Rollback

- Disable via `DASHBOARD_AGENTIC_DIAG=false`.
