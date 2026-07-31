# AD9 — Human Approval Gate for Sensitive Commands

## Scope

Require explicit human approval for any sensitive/non-read command path proposed by the agent.

## Implementation Tasks

1. Add `needs_approval` job state.
2. Add approval payload schema (command/reason/risk/status).
3. Add UI Approve/Reject controls.
4. Add backend endpoints to apply decision.
5. Implement reject fallback: continue with alternate read-only conclusion.

## Pass Criteria

- Sensitive command is never auto-executed.
- Approve transitions job to complete with approved-path finding.
- Reject transitions job to complete with alternate-path finding.

## Real Test Cases

- `TC-AD9-01`: job enters `needs_approval` with pending request.
- `TC-AD9-02`: approve -> completion and approved note.
- `TC-AD9-03`: reject -> completion and alternate recommendation.
- `TC-AD9-04`: invalid job/decision returns 404/validation error safely.

## Rollback

- Disable agentic deep diagnosis via kill switch.
