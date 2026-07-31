# AD4 — Shared Namespace Evidence Optimization

## Scope

Reduce duplicate MCP calls by collecting shared namespace evidence once, then using it across all failed-app deep checks.

## Implementation Tasks

1. Add namespace evidence snapshot job (pods/events/routes/services/policies summary).
2. Reference snapshot in each app job before issuing app-specific MCP calls.
3. Track evidence version/hash per scan to avoid stale cross-scan reuse.

## Pass Criteria

- Total MCP calls for multi-failure namespace drops materially vs AD2 baseline.
- Findings quality is unchanged or improved.
- Scan isolation preserved (no cross-scan contamination).

## Real Test Cases

- `TC-AD4-01`: 10 failed apps -> call count reduced vs per-app full read.
- `TC-AD4-02`: Shared snapshot missing one field -> app job falls back to app-specific read.
- `TC-AD4-03`: New refresh invalidates prior snapshot and rebuilds cleanly.

## Rollback

- Feature flag to disable shared evidence mode while keeping AD2 active.
