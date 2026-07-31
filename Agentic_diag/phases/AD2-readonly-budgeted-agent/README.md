# AD2 — Read-Only MCP Execution with Budgets

## Scope

Run the existing agent in dashboard-mode profile with strict read-only MCP policy and per-app execution budgets.

## Implementation Tasks

1. Reuse existing agent stack with a `dashboard_deep_diag` profile.
2. Enforce MCP read-only allowlist (example: pods/events/logs/resources GET/list).
3. Enforce per-app hard budgets:
   - `DASHBOARD_AGENTIC_APP_MAX_TIME_SEC`
   - `DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS`
   - `DASHBOARD_AGENTIC_APP_MAX_RETRIES`
4. Produce compact app-card findings schema (not chat prose).

## Pass Criteria

- Agent never invokes write/mutate tools in dashboard profile.
- Tool and time budgets are enforced deterministically.
- Jobs return structured findings with evidence and confidence.

## Real Test Cases

- `TC-AD2-01`: Agent attempts non-allowlisted tool -> blocked and logged, job fails safely.
- `TC-AD2-02`: App hits `MAX_MCP_CALLS=10` -> job stops with budget-exhausted status.
- `TC-AD2-03`: App hits `MAX_TIME_SEC=45` -> job ends as timeout with partial findings.
- `TC-AD2-04`: Retry policy applies once then marks error.
- `TC-AD2-05`: Findings include evidence references to exact MCP reads.

## Rollback

- Disable via `DASHBOARD_AGENTIC_DIAG=false`.
