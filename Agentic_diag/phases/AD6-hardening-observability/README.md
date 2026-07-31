# AD6 — Hardening, Metrics, and Runbook

## Scope

Production hardening: observability, retries, chaos/error-path validation, and operational runbook.

## Implementation Tasks

1. Add metrics:
   - queue depth
   - jobs by state
   - avg duration
   - timeout/error rates
   - MCP call count per app
2. Add structured logging + trace IDs per app job.
3. Add retry/backoff tuning and jitter.
4. Publish operator runbook:
   - how to disable agentic quickly
   - how to inspect stuck jobs
   - how to tune concurrency and budgets

## Pass Criteria

- On-call can identify bottlenecks/failures from metrics + logs.
- Failure modes are documented with clear mitigations.
- Kill switch restores deterministic-only behavior immediately.

## Real Test Cases

- `TC-AD6-01`: Inject MCP latency spikes -> timeout metrics and logs reflect failures.
- `TC-AD6-02`: Inject partial MCP permission denials -> cards show partial findings cleanly.
- `TC-AD6-03`: Toggle kill switch during active jobs -> new jobs stop and UI falls back safely.
- `TC-AD6-04`: Verify observability dashboards show per-phase SLOs.

## Rollback

- `DASHBOARD_AGENTIC_DIAG=false` plus worker drain procedure from runbook.
