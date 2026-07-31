# AD13 — Progressive Live Step Updates

## Scope

Persist and expose steps as they happen so the card shows Step 1 → Step 2 → …
during the run (poll-based progressive UI), not only a one-shot flash at the end.

## Implementation Tasks

1. After each `_step`, write steps/current_step/status to the in-memory job immediately.
2. Ensure `apply_to_report` returns live steps for queued/running/needs_approval jobs.
3. Frontend: while agentic status is queued/running/needs_approval, poll dashboard more frequently
   and render steps incrementally (keep Approve/Reject when pending).
4. Avoid full-card flicker where possible (preserve expanded state).

## Pass Criteria

- Mid-run job snapshot includes partial `steps` (not empty until complete).
- UI polling continues while status in {queued, running, needs_approval}.
- Final complete/needs_approval still renders correctly.
- No regression when agentic disabled.

## Real Test Cases

1. Simulate mid-run: after first two steps, job.steps length >= 2 and status=running.
2. Frontend markers include progressive poll for needs_approval + running.
3. Full pytest green.

## Rollback

Stop mid-run step persistence; only attach steps at end (previous behavior).