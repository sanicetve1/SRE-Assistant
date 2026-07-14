# Phase 1 — Test Cases

Automated test specifications for the session foundation layer.  
Implemented in `tests/phase01/`. Run with:

```powershell
pytest tests/phase01/ -v
```

---

## TC-01 — Initial state creation

| Field | Value |
|-------|-------|
| **ID** | TC-01 |
| **File** | `tests/phase01/test_state.py` |
| **Function** | `test_create_initial_state` |

**Setup:** None

**Action:** Call `create_initial_state()`

**Assert:**

- `schema_version == 1`
- `turn_count == 0`
- `active_subjects == []`
- `facts == []`
- `messages_recent == []`
- `messages_summary is None`
- `iteration_count == 0`
- `evidence_this_turn == []`
- `status == "done"` (or initial idle status)

---

## TC-02 — Run scope reset preserves session scope

| Field | Value |
|-------|-------|
| **ID** | TC-02 |
| **File** | `tests/phase01/test_state.py` |
| **Function** | `test_reset_run_scope_preserves_session` |

**Setup:** State with `turn_count=3`, `messages_recent=[...]`, `iteration_count=5`, `evidence_this_turn=[{"tool": "x"}]`

**Action:** Call `reset_run_scope(state)`

**Assert:**

- `turn_count` unchanged (still 3)
- `messages_recent` unchanged
- `iteration_count == 0`
- `evidence_this_turn == []`
- `pending_tool_calls == []`
- `resolution_hints == []`

---

## TC-03 — SessionStore save and load round-trip

| Field | Value |
|-------|-------|
| **ID** | TC-03 |
| **File** | `tests/phase01/test_session_store.py` |
| **Function** | `test_session_store_round_trip` |

**Setup:** Temporary `SESSION_DB_PATH` (pytest tmp path); fresh store

**Action:**

1. Create state with `turn_count=1`, one message in `messages_recent`
2. `await store.save("anonymous:tc03", state)`
3. `loaded = await store.load("anonymous:tc03")`

**Assert:**

- `loaded is not None`
- `loaded["turn_count"] == 1`
- `len(loaded["messages_recent"]) == 1`
- `loaded["schema_version"] == 1`

---

## TC-04 — Two turns same thread increment turn_count

| Field | Value |
|-------|-------|
| **ID** | TC-04 |
| **File** | `tests/phase01/test_graph_phase1.py` |
| **Function** | `test_two_turns_same_thread` |

**Setup:** Fresh store; `thread_id = "anonymous:tc04"`

**Action:**

1. `await run_turn(thread_id, "hello turn 1")`
2. `state2 = await run_turn(thread_id, "hello turn 2")`

**Assert:**

- `state2["turn_count"] == 2`
- `len(state2["messages_recent"]) >= 2` (user + assistant per turn)
- Second turn's user message text present in `messages_recent`

---

## TC-05 — Different thread_ids are isolated

| Field | Value |
|-------|-------|
| **ID** | TC-05 |
| **File** | `tests/phase01/test_session_store.py` |
| **Function** | `test_thread_isolation` |

**Setup:** Fresh store

**Action:**

1. Save state A: `thread_id="anonymous:a"`, `turn_count=1`
2. Save state B: `thread_id="anonymous:b"`, `turn_count=5`
3. Load both

**Assert:**

- Load A → `turn_count == 1`
- Load B → `turn_count == 5`

---

## TC-06 — messages_recent limit enforcement

| Field | Value |
|-------|-------|
| **ID** | TC-06 |
| **File** | `tests/phase01/test_state.py` |
| **Function** | `test_messages_recent_limit` |

**Setup:** `MESSAGES_RECENT_MAX=20`; state with 20 messages already in `messages_recent`

**Action:** Call `append_message(state, role="user", content="message 21")` (or equivalent helper used by `save_session`)

**Assert:**

- `len(state["messages_recent"]) <= 20`
- Oldest message dropped (FIFO)

---

## TC-07 — migrate_state v1 no-op

| Field | Value |
|-------|-------|
| **ID** | TC-07 |
| **File** | `tests/phase01/test_state.py` |
| **Function** | `test_migrate_state_v1_noop` |

**Setup:** State with `schema_version=1`

**Action:** `migrated = migrate_state(state)`

**Assert:**

- `migrated["schema_version"] == 1`
- Session fields unchanged
- No exception raised

---

## TC-08 — Graph invoke turn 1 reaches END

| Field | Value |
|-------|-------|
| **ID** | TC-08 |
| **File** | `tests/phase01/test_graph_phase1.py` |
| **Function** | `test_graph_turn1_completes` |

**Setup:** Fresh store; new `thread_id`

**Action:** `await run_turn(thread_id, "first message")`

**Assert:**

- No exception
- Final `turn_count == 1`
- Checkpoint file exists at `SESSION_DB_PATH`
- `status == "done"` after turn

---

## TC-09 — Graph invoke turn 2 sees prior messages

| Field | Value |
|-------|-------|
| **ID** | TC-09 |
| **File** | `tests/phase01/test_graph_phase1.py` |
| **Function** | `test_graph_turn2_loads_prior_messages` |

**Setup:** Complete turn 1 with message `"remember this"`

**Action:** Complete turn 2 with message `"second turn"`

**Assert:**

- Some message in `messages_recent` contains `"remember this"`
- `turn_count == 2`
- Run scope reset: `iteration_count == 0` after turn 2

---

## Test file map

| File | Test IDs |
|------|----------|
| `tests/phase01/test_state.py` | TC-01, TC-02, TC-06, TC-07 |
| `tests/phase01/test_session_store.py` | TC-03, TC-05 |
| `tests/phase01/test_graph_phase1.py` | TC-04, TC-08, TC-09 |

---

## Coverage gaps (acceptable in Phase 1)

| Not tested | Reason |
|------------|--------|
| LLM calls | Out of scope |
| Tool execution | Phase 2 |
| `active_subjects` / `facts` mutation | Phase 4 (FactExtractor) |
| Concurrent writes | SQLite single-user dev only |

Record run results in [test-results.md](test-results.md).
