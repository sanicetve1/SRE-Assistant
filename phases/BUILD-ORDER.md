# Build Order — Phases 1–7

One-page map of implementation order, dependencies, and milestone gates.

```mermaid
flowchart LR
    P1[Phase1 Session]
    P2[Phase2 Tools]
    P3[Phase3 LLM]
    P4[Phase4 ResolveFacts]
    P5[Phase5 Clarify]
    P6[Phase6 API]
    P7[Phase7 OCP MCP]

    P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7
```

---

## Phase summary

| Phase | Builds | Requires | Gate to proceed |
|-------|--------|----------|-----------------|
| **1** | `state.py`, `SessionStore`, `load_session`, `save_session`, graph skeleton | Python 3.12+, LangGraph | Two turns same `thread_id` restore state |
| **2** | `MockMathProvider`, registry, policy, `run_tools`, `select_tools` | Phase 1 | Tools execute; policy blocks unknown tool |
| **3** | `agent_think`, `format_answer`, LLM client, prompts | Phase 2 + LLM API key | "5 plus 3" returns 8 |
| **4** | `resolve_references`, `FactExtractor` (math profile) | Phase 3 | Turn 2 uses session memory |
| **5** | Low-confidence clarification routing | Phase 4 | Ambiguous question triggers clarification |
| **6** | FastAPI `/api/chat`, SSE events | Phase 5 | API stream works end-to-end |
| **7** | `OCPMCPProvider`, ocp FactExtractor profile | Phase 6 + openshift-mcp-server | Real cluster query works |

---

## Milestone gates (demo checkpoints)

### Gate A — after Phase 1

Demo: run two CLI turns on same `thread_id`; show `turn_count=2` and accumulated `messages_recent`.

No LLM cost. Proves session layer works.

### Gate B — after Phase 4 (recommended stop-before-OCP)

Demo: three-turn math conversation:

1. "What is 5 plus 3?" → 8
2. "Subtract 2 from that" → 6
3. "Add 10 to the first result" → clarification

Proves full agent behavior with mock tools. **Swap to OCP at Phase 7 only.**

### Gate C — after Phase 7

Demo: real OCP investigation question via same graph.

---

## What each phase explicitly excludes

| Phase | Not in scope |
|-------|--------------|
| 1 | LLM, tools, FactExtractor, API |
| 2 | LLM, resolve_references, FactExtractor |
| 3 | resolve_references, FactExtractor, multi-turn entity memory |
| 4 | Clarification path, API, OCP |
| 5 | API, OCP |
| 6 | OCP MCP |
| 7 | Dashboard, connection layer (separate per architecture.md) |

---

## Layer mapping

| Architecture layer | Introduced in |
|--------------------|---------------|
| Layer 1 — Graph nodes | Phase 1 (skeleton) → Phase 3–5 (full) |
| Layer 2 — Tool router | Phase 2 |
| Layer 3 — Providers | Phase 2 (mock-math) → Phase 7 (ocp-mcp) |
| SessionStore | Phase 1 |
| FactExtractor | Phase 4 |

---

## Rollback between phases

Each phase folder has its own `rollback-plan.md`. General rule:

- Phases are **sequential commits** — revert the phase commit to roll back
- Phase 1 rollback is safe — no later phase code exists until that phase is implemented
- Do not start Phase N+1 until Phase N passing criteria are met
