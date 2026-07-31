# OCP Cluster Agent — Phased Build Index

> **Architecture reference:** [Architecture-nodes.md](../Architecture-nodes.md)  
> **System context:** [architecture.md](../architecture.md)  
> **Diagnostic engine (root-cause track):** [../diagnostic/README.md](../diagnostic/README.md) — Phases D01–D07, does not replace Phases 1–14
> **Dashboard-first diagnosis (DD track):** [../dashboard-diagnosis/README.md](../dashboard-diagnosis/README.md) — root cause + plan on each app card
> **App card enrichment (AE track):** [../app-card-enrichment/README.md](../app-card-enrichment/README.md) — pod/app metrics + full OCP resource inventory per card
> **Platform diagnosis (PD track):** [../platform-diagnosis/README.md](../platform-diagnosis/README.md) — Tier-2 platform root causes in the engine

This folder tracks the **incremental implementation** of the investigation agent. Each build phase has its own subfolder with passing criteria, benchmarks, rollback plan, test cases, and manual verification steps.

**Approach:** Custom 7-node LangGraph (not LangGraph prebuilt `create_react_agent`). Mock math tools first; OCP MCP plugged in at Phase 7.

---

## Build phases

| Phase | Folder | Name | Status | Milestone |
|-------|--------|------|--------|-----------|
| **1** | [phase-01-session-foundation/](phase-01-session-foundation/) | Session foundation | **PASSED (2026-07-14)** | Checkpoint persists across turns (no LLM) |
| **2** | [phase-02-mock-tools/](phase-02-mock-tools/) | Mock tools + policy + `run_tools` | **PASSED (2026-07-14)** | `add`/`subtract` execute; unknown tool denied |
| **3** | [phase-03-llm-wiring/](phase-03-llm-wiring/) | LLM (`agent_think` + `format_answer`) | **PASSED (2026-07-14)** | "5 plus 3" → correct answer |
| **4** | [phase-04-resolve-and-facts/](phase-04-resolve-and-facts/) | `resolve_references` + FactExtractor (math) | **PASSED (2026-07-14)** | Turn 2: "subtract 2 from that" |
| **5** | [phase-05-clarification/](phase-05-clarification/) | Clarification path | **PASSED (2026-07-14)** | Ambiguous question → asks user |
| **6** | [phase-06-api-sse/](phase-06-api-sse/) | FastAPI + SSE | **PASSED (2026-07-14)** | End-to-end via `/api/chat/stream` |
| **7** | [phase-07-ocp-mcp/](phase-07-ocp-mcp/) | OCP MCP provider swap | **CODE COMPLETE (2026-07-14)** | Real cluster query works |

See [BUILD-ORDER.md](BUILD-ORDER.md) for dependencies and gate criteria between phases.

---

## Phase folder contents

Each phase subfolder contains:

| File | Purpose |
|------|---------|
| `README.md` | Scope, files to implement, dependencies |
| `passing-criteria.md` | Definition of done |
| `benchmark.md` | Performance and size targets |
| `rollback-plan.md` | How to undo if phase fails |
| `test-cases.md` | Automated test specifications |
| `test-results.md` | Test run log (updated after each run) |
| `manual-test-steps.md` | Human verification checklist |

---

## Current focus

**All 7 phases implemented.** **81 tests** pass with mock/FakeMCP (no cluster).

For **live OCP investigation** (Gate C): configure `.env` with
`TOOL_PROVIDERS=ocp-mcp`, start openshift-mcp-server, set `WATCH_NAMESPACES`,
then see [phase-07-ocp-mcp/manual-test-steps.md](phase-07-ocp-mcp/manual-test-steps.md).

Dev UI at `http://localhost:8000` — badge switches to "Phase 7 — OCP MCP"
when `ocp-mcp` is in `TOOL_PROVIDERS`.

---

## Supporting docs (project root)

| File | Purpose |
|------|---------|
| [.env.example](../.env.example) | Environment variable template |
| [Architecture-nodes.md](../Architecture-nodes.md) | Agent graph design |
| [architecture.md](../architecture.md) | System-wide architecture |
