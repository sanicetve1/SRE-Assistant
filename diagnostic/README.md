# Diagnostic Engine Track

> **Status:** D01–D07 PASSED (2026-07-16) — engine track complete for v1  
> **Depends on:** Agent Phases 1–14 (working chat + dashboard + playbooks)  
> **Does not replace:** Existing LangGraph agent — it becomes the **control plane** for OCP root-cause investigation  
> **Related:** [ARCHITECTURE.md](ARCHITECTURE.md) · [BUILD-ORDER.md](BUILD-ORDER.md) · agent [roadmap.md](../roadmap.md)

## Why this track exists

The agent loop (LLM ↔ tools) is wired, but **stop / next-probe / root-cause** are mostly LLM-decided. That produces early answers and wrong suggestions (e.g. scale `deploy/` for a StatefulSet).

This track adds a **deterministic diagnostic engine**:

```text
Sensors (MCP + AppFlowScanner)
    → Engine (hop walk + cause catalog + next_probe)
    → Diagnosis (typed verdict)
    → LLM (narrate only)
    → Suggestions (bound to root_cause)
```

The engine is the backbone that makes the product useful for real OCP troubleshooting. The LLM remains the communication layer.

**Sandbox apps (`flow-*`) appear only as test fixtures** — frozen examples of universal failure shapes. The engine matches hops/causes for **any** app on a real cluster; it is not hardcoded to those names.

## Non-breaking build principle

Every phase ships behind a mode flag. Default stays **current behavior** until a phase gate passes and mode is promoted.

| Mode | Behavior |
|------|----------|
| `off` | Exact today’s path (playbooks + LLM gather + ranking) |
| `shadow` | Engine runs; logs/`diagnosis` on state; **answer unchanged** |
| `gather` | Engine owns `next_probe` when incomplete; LLM still writes freely |
| `full` | High-confidence Diagnosis drives report packet + Copy cards; low confidence falls back |

Rollback = set mode back one step (or `off`). No need to revert code for ops safety.

## Phase map (summary)

| Phase | Name | Breaks prod? | Gate |
|-------|------|--------------|------|
| [D01](phase-d01-contracts-fixtures/) | Contracts + fixtures | No (library only) | **PASSED** schema + fixture corpus |
| [D02](phase-d02-offline-scorer/) | Offline hop/cause scorer | No | **PASSED** fixtures → expected causes |
| [D03](phase-d03-shadow-mode/) | Shadow in graph | No (shadow) | **PASSED** |
| [D04](phase-d04-engine-gather/) | Engine-controlled gather | Opt-in | **PASSED** |
| [D05](phase-d05-verdict-binding/) | Bind report + suggestions | Opt-in | **PASSED** |
| [D06](phase-d06-dashboard-seed/) | Seed from AppFlow hops | Opt-in | **PASSED** |
| [D07](phase-d07-catalog-hardening/) | Catalog + scoping harden | Additive | **PASSED** |
| [D08+](BUILD-ORDER.md#future-enhancements-d08) | Probes / RAG / verify | Later | Extensibility only |

## What we reuse (do not rewrite)

| Existing asset | Role in engine |
|----------------|----------------|
| `AppFlowScanner` hop chain | Observation spine (Route → … → Pods) |
| `change_context` workload kind/replicas | Kill/confirm `scaled_to_zero` |
| MCP read tools | Probe adapters (`next_probe`) |
| Playbooks / `suggested_actions` | Migrate into cause → action map |
| Investigate prompt from dashboard | Seed hops into engine |

## Folder layout

```text
diagnostic/
  README.md                 ← this file
  ARCHITECTURE.md           ← design (extensible)
  BUILD-ORDER.md            ← dependencies + gates
  phase-d01-…/
  …
```

Implementation code will live under `app/diagnostic/` when D01 starts (not created until that phase is built).
