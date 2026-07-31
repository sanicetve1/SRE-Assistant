# AD8 — Step Timeline Visibility

## Scope

Show transparent step-by-step analysis on each app card while deep diagnosis runs.

## Implementation Tasks

1. Add step schema (`index/title/detail/tool/status`).
2. Persist steps in job state as investigation progresses.
3. Render step timeline on app card.
4. Show current step + call budget progress.

## Pass Criteria

- Running/complete jobs show at least one step entry.
- Current step advances as job progresses.
- Card displays `calls used / call budget`.

## Real Test Cases

- `TC-AD8-01`: running job includes visible step list.
- `TC-AD8-02`: complete job shows final step and findings.
- `TC-AD8-03`: timeout job preserves completed steps for traceability.

## Rollback

- Hide timeline rendering when agentic disabled.
