# Phase 1 — Passing Criteria

Phase 1 is **complete** when every item below is true.

---

## Automated tests

- [ ] `pytest tests/phase01/ -v` exits with code 0
- [ ] All 9 test cases (TC-01 through TC-09) pass — see [test-cases.md](test-cases.md)
- [ ] Test results recorded in [test-results.md](test-results.md)

---

## Functional criteria

### Session persistence

- [ ] Turn 1 on `thread_id = "anonymous:test-001"` creates a SQLite checkpoint at `SESSION_DB_PATH`
- [ ] Turn 2 on the **same** `thread_id` loads prior state
- [ ] `turn_count` is `1` after turn 1, `2` after turn 2
- [ ] `messages_recent` contains user + assistant entries for each completed turn
- [ ] `schema_version` remains `1` across turns

### Run scope reset

- [ ] After each turn completes, run-scoped fields are reset:
  - `iteration_count == 0`
  - `evidence_this_turn == []`
  - `pending_tool_calls == []`
  - `resolution_hints == []`
  - `current_question == ""` (or cleared)
  - `status == "done"`

### Session isolation

- [ ] Two different `thread_id` values do not share state
- [ ] `anonymous:conv-a` and `anonymous:conv-b` have independent `turn_count` and `messages_recent`

### Memory limits

- [ ] After 21 turns on one thread, `messages_recent` length does not exceed `MESSAGES_RECENT_MAX` (default 20)
- [ ] A log warning is emitted when truncation occurs

### Migration stub

- [ ] `migrate_state()` is callable and returns valid state for `schema_version=1`
- [ ] No error when loading a v1 checkpoint

---

## Non-functional criteria

- [ ] No LLM API calls made (no `OPENAI_API_KEY` or equivalent required)
- [ ] No tool provider imports or MCP client code
- [ ] Graph completes in under 1 second per turn on local machine
- [ ] Checkpoint round-trip under 100ms — see [benchmark.md](benchmark.md)

---

## Code quality

- [ ] All Phase 1 files listed in [README.md](README.md) exist
- [ ] `app/agent/graph.py` wires only `load_session` and `save_session` (no other nodes in graph)
- [ ] Nodes use `SessionStore` interface — not direct SQLite calls outside `session_store.py` / `checkpointer.py`
- [ ] `AgentState` fields match [Architecture-nodes.md](../../Architecture-nodes.md) Section 6

---

## Sign-off checklist

| Check | Owner | Date |
|-------|-------|------|
| Automated tests pass | | |
| Manual test steps completed | | |
| Benchmarks within target | | |
| Ready for Phase 2 | | |

---

## Gate to Phase 2

**Proceed only when all boxes above are checked.**

Phase 2 adds `MockMathProvider` and `run_tools` on top of this session layer. If Phase 1 persistence is broken, every later phase will fail in hard-to-debug ways.
