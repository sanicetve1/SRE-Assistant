# Phase 1 — Session Foundation

> **Status:** Documented — implementation not started  
> **Architecture:** [Architecture-nodes.md](../../Architecture-nodes.md) Sections 6, 6.2, 10

## Goal

Prove the **session layer** works before adding LLM, tools, or domain logic.

After Phase 1, two turns on the same `thread_id` restore `turn_count`, `messages_recent`, and session fields. Run-scoped fields reset each turn.

---

## In scope

| Component | Description |
|-----------|-------------|
| `AgentState` | Full TypedDict per Architecture-nodes Section 6 |
| `schema_version` | Starts at `1`; `migrate_state()` stub |
| `SessionStore` | Protocol + `LangGraphCheckpointerStore` (SQLite) |
| `load_session` node | Load checkpoint, migrate, increment `turn_count`, reset run scope |
| `save_session` node | Append messages, enforce limits, persist checkpoint |
| Graph skeleton | `load_session` → `save_session` → END only |
| CLI script | `scripts/run_phase1_turn.py` for manual two-turn test |
| Unit + integration tests | `tests/phase01/` |

---

## Out of scope (deferred to later phases)

| Component | Deferred to |
|-----------|-------------|
| LLM / `agent_think` / `format_answer` | Phase 3 |
| Tools / `run_tools` / `select_tools` | Phase 2 |
| `resolve_references` | Phase 4 |
| `FactExtractor` | Phase 4 |
| Policy engine | Phase 2 |
| FastAPI / SSE | Phase 6 |
| OCP MCP | Phase 7 |

Phase 1 `save_session` appends user message and a **placeholder assistant echo** (no LLM). Example: `"[phase1] received: {user_message}"`.

---

## Files to implement

### Project setup

| File | Purpose |
|------|---------|
| `requirements.txt` | `langgraph`, `langgraph-checkpoint-sqlite`, `pytest`, `pytest-asyncio` |
| `.env.example` | `SESSION_DB_PATH`, `CURRENT_SCHEMA_VERSION` |
| `app/__init__.py` | Package root |
| `app/config.py` | Load env vars |

### Agent core

| File | Purpose |
|------|---------|
| `app/agent/state.py` | `AgentState`, `Entity`, `Fact`, `Message`, `ResolutionHint`; helpers: `create_initial_state()`, `reset_run_scope()`, `primary_subject()`, `append_message()` |
| `app/agent/session_store.py` | `SessionStore` protocol + `LangGraphCheckpointerStore` |
| `app/agent/checkpointer.py` | SQLite checkpointer factory from `SESSION_DB_PATH` |
| `app/agent/migrate.py` | `migrate_state(state) -> state`; v1 no-op |
| `app/agent/graph.py` | Compile minimal Phase 1 graph |
| `app/agent/orchestrator.py` | `async run_turn(thread_id, user_message) -> AgentState` |

### Nodes

| File | Purpose |
|------|---------|
| `app/agent/nodes/load_session.py` | Load + migrate + increment turn + reset run scope |
| `app/agent/nodes/save_session.py` | Append messages, enforce `messages_recent` limit, save |
| `app/agent/nodes/_stubs.py` | Placeholder stubs for future nodes (not wired in Phase 1) |

### Scripts and tests

| File | Purpose |
|------|---------|
| `scripts/run_phase1_turn.py` | CLI: `--thread-id`, `--message`; prints final state JSON |
| `tests/phase01/test_state.py` | TC-01, TC-02, TC-06, TC-07 |
| `tests/phase01/test_session_store.py` | TC-03, TC-05 |
| `tests/phase01/test_graph_phase1.py` | TC-04, TC-08, TC-09 |

---

## Dependencies

```
langgraph>=0.2
langgraph-checkpoint-sqlite>=2.0
pytest>=8.0
pytest-asyncio>=0.24
```

No OpenAI / LLM packages in Phase 1.

---

## Environment variables

See [.env.example](../../.env.example):

| Variable | Default | Purpose |
|----------|---------|---------|
| `SESSION_DB_PATH` | `./data/checkpoints.db` | SQLite checkpoint file |
| `CURRENT_SCHEMA_VERSION` | `1` | Expected state schema version |
| `MESSAGES_RECENT_MAX` | `20` | Max turns in `messages_recent` |

---

## Phase 1 graph

```mermaid
flowchart LR
    start([UserMessage]) --> load[load_session]
    load --> save[save_session]
    save --> endNode([END])
```

---

## Documentation in this folder

| Doc | Purpose |
|-----|---------|
| [passing-criteria.md](passing-criteria.md) | Definition of done |
| [benchmark.md](benchmark.md) | Performance targets |
| [rollback-plan.md](rollback-plan.md) | How to undo |
| [test-cases.md](test-cases.md) | Automated test specs |
| [test-results.md](test-results.md) | Run log (fill after implementation) |
| [manual-test-steps.md](manual-test-steps.md) | Human verification |

---

## Next phase

When all passing criteria are met, proceed to **Phase 2 — Mock tools + policy + run_tools**.

See [../BUILD-ORDER.md](../BUILD-ORDER.md).
