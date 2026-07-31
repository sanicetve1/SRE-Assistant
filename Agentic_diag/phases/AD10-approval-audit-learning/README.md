# AD10 — Approval Audit Trail and Learning Feed

## Scope

Persist approve/reject decisions so they can be reviewed now and used for ranking/learning later.

## Implementation Tasks

1. Add append-only audit log entries for approval decisions.
2. Include app/namespace/scan/command/decision/timestamp.
3. Add retrieval endpoint or export helper for audits.
4. Document privacy and retention controls.

## Pass Criteria

- Every approve/reject action creates one audit record.
- Audit records are queryable/exportable for later analysis.
- Logging failures do not crash dashboard flow.

## Real Test Cases

- `TC-AD10-01`: approve action appends a valid JSON record.
- `TC-AD10-02`: reject action appends a valid JSON record.
- `TC-AD10-03`: log path unavailable -> graceful error handling.
- `TC-AD10-04`: exported audits can be parsed for trend analysis.

## Rollback

- Disable approval logging feature path via config if needed.
