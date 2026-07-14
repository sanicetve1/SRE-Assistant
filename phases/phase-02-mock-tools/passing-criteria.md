# Phase 2 — Passing criteria

Phase 2 is **done** when all of the following hold.

## Automated (pytest)

- [ ] All Phase 1 tests still pass (no regression): `tests/phase01/` 10/10.
- [ ] All Phase 2 tests pass: `tests/phase02/` 20/20.
- [ ] `MockMathProvider` lists `add`/`subtract` and computes correctly (TC-10).
- [ ] Registry namespaces IDs as `mock-math:add` and rejects unknown providers / bare IDs (TC-11).
- [ ] Policy engine: allowed rules pass; unknown tools, unnamespaced IDs, disallowed categories, and explicit `deny` scope are all rejected (TC-12).
- [ ] `parse_command` parses word and infix forms, returns None for non-commands (TC-13).
- [ ] End-to-end: "add 5 3" through the full graph produces "add(5, 3) = 8" in `messages_recent` (TC-14).
- [ ] Evidence recorded with `ok=true` and correct output; `selected_tools` populated (TC-14).
- [ ] Sessions persist across tool turns; `turn_count` increments (TC-15).
- [ ] A pending call denied by policy is reported as blocked, never executed (TC-16).

## Functional (via dev UI or API)

- [ ] `docker compose up -d --build` serves the UI at `http://localhost:8000`.
- [ ] Chat: `add 5 3` answers "add(5, 3) = 8"; follow-up `subtract 10 4` answers on turn 2 of the same thread.
- [ ] State tab shows `turn_count`, `messages_recent` growing across turns.
- [ ] Tools tab lists both mock tools as `allowed` / category `read`.
- [ ] Tests tab: "Run all" reports PASSED with 30 tests.

## Non-functional

- [ ] No LLM dependency added (no API keys required to run anything in this phase).
- [ ] Policy denials are logged with thread_id (`policy: DENY ...`).
- [ ] `parse_command` is clearly marked as a Phase 3 throwaway.
