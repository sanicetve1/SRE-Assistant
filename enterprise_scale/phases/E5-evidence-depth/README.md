# E5 — Evidence pack depth

## Scope

Prefer Exception/Fatal/OOM/stack lines in triage log compaction; tighten warning-event filter for the agentic evidence pack.

## Tests

- `TC-E5-01`: stack log lines survive compaction
- `TC-E5-02`: evidence pack exposes `stack_snippets`
