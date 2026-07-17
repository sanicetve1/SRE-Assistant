# Phase D03 — Shadow mode in the graph

> **Depends on:** D02  
> **Unlocks:** D04 engine gather; D06 seed (can start in parallel after D03)  
> **Mode:** `shadow` (opt-in) — **answers must not change**

## Goal

Run `diagnose()` on a Snapshot built from **this turn’s evidence** (and optional question hints), attach `state["diagnosis"]`, log it — **without** changing tool forcing, report text, or suggestions.

Proves the engine sees real sessions before it is allowed to steer.

## In scope

| Component | Change | Safety |
|-----------|--------|--------|
| `AgentState` | Optional `diagnosis: dict \| None` | Default null |
| Snapshot builder (v0) | `app/diagnostic/snapshot.py` from facts/evidence/question regex | Best-effort |
| Hook | After evidence updates / before or inside `format_answer` | Only if mode=`shadow`\|`gather`\|`full` |
| Logging | Structured log line with root_cause + confidence | — |
| Metrics optional | Count shadow vs empty diagnosis | — |

## Out of scope

- Changing `maybe_force_tool_gathering`
- Changing prompts or Copy cards
- Requiring high-quality Snapshot (unknown hops OK)

## Compatibility contract

**Golden tests:** with mode `shadow`, SSE/`final_answer` and `suggested_actions` match mode `off` for the same mocked LLM+tools fixtures (byte-stable or normalized).

## Gate demo

1. Mode `off` — no `diagnosis` on state  
2. Mode `shadow` — investigate sandbox app; logs show Diagnosis; UI answer identical to prior baseline  
3. Math profile — diagnosis skipped

## Tests

`tests/diagnostic/d03/` + extend phase11 format_answer tests for parity
