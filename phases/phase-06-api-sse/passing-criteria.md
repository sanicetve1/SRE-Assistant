# Phase 6 — Passing criteria

## Automated (pytest)

- [ ] Phases 1–5 unchanged: 56/56 still pass.
- [ ] Phase 6 suite passes: 11/11 (`tests/phase06/`).
- [ ] Event mapping: thinking, tool_call, evidence (incremental), answer,
      clarification, done, deterministic fallback (TC-34).
- [ ] HTTP stream: `add 5 3` emits evidence + answer + done (TC-35).
- [ ] `conversation_id` + `user_id` compose `thread_id`; turn_count
      increments across stream calls (TC-36).
- [ ] Clarification turn emits `clarification` event, not `answer` (TC-37).
- [ ] Legacy `POST /api/chat` JSON still works (TC-38).
- [ ] `/api/info` reports mode (TC-39).

## Functional (via dev UI)

- [ ] Sending a message shows progress chips (thinking / tool / evidence)
      before the final answer appears.
- [ ] Clarification turns show an amber "needs clarification" bubble.
- [ ] Browser refresh restores chat history from `/api/state` for the
      current thread id.
- [ ] **New thread** button resets to turn 1.
- [ ] Tests tab → Run all → 67 passed.

## Non-functional

- [ ] SSE response uses `text/event-stream` with `Cache-Control: no-cache`.
- [ ] No new runtime dependencies beyond existing FastAPI stack.
