# AD7 — Manual Trigger UX (Per App)

## Scope

Make deep diagnosis user-triggered per app card, not automatic for all failed apps.

## Implementation Tasks

1. Add `DASHBOARD_AGENTIC_AUTO_ENQUEUE` flag (default false).
2. Add app-card button: `Run agent analysis`.
3. Add manual API trigger endpoint for a specific app.
4. Keep deterministic dashboard load unchanged and fast.

## Pass Criteria

- Failed cards do not auto-queue when auto-enqueue flag is false.
- Clicking button queues only the selected app.
- Queue state appears on that card only.

## Real Test Cases

- `TC-AD7-01`: auto-enqueue false -> no queued jobs after first load.
- `TC-AD7-02`: manual trigger for app A queues app A only.
- `TC-AD7-03`: manual trigger on healthy app rejected safely (400).

## Rollback

- Keep feature off via `DASHBOARD_AGENTIC_DIAG=false`.
