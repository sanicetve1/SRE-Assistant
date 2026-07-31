# E7 — Approval execution or clear handoff

## Scope

- Flag `DASHBOARD_AGENTIC_EXECUTE_APPROVED` (default false)
- Flag off: Approve audits + explicit “not executed — copy/run”
- Flag on: allowlisted `oc scale` / `oc delete pod` via cluster client

## Tests

- `TC-E7-01`: flag off → handoff suggestion, no mutation
- `TC-E7-02`: flag on + scale → replicas change in fake client
- `TC-E7-03`: non-allowlisted command not executed
