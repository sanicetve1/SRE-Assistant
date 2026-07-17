# Phase D05 — Verdict binding (report + suggestions)

> **Depends on:** D04  
> **Unlocks:** Calling the engine “useful” for operators; D07 hardening  
> **Mode:** `full` (opt-in) — **first mode that changes user-visible answers**

## Goal

When Diagnosis is `complete` with confidence ≥ threshold:

1. LLM receives a **Diagnosis packet** and must narrate it (not invent another cause).
2. `suggested_actions` / Operator actions come from `diagnosis.operator_actions`.
3. If `inconclusive` or low confidence → **fallback** to today’s playbook + LLM path.

This is the phase that makes the product trustworthy — still safe via fallback + flag.

## In scope

| Component | Change |
|-----------|--------|
| Prompts | Conditionally inject Diagnosis JSON/YAML block in `full` |
| `format_answer` | Prefer engine operator section merge when complete |
| `suggested_actions.py` | If `state["diagnosis"]` complete → map actions; else legacy |
| Confidence gate | Configurable `DIAGNOSTIC_MIN_CONFIDENCE` (default 0.85) |
| Playbooks | Remain fallback; start documenting CauseId ↔ old playbook id map |

## Compatibility

| Mode | User-visible change |
|------|---------------------|
| `off` / `shadow` | None |
| `gather` | Tools differ; report/suggestions still legacy |
| `full` | Report + Copy cards follow Diagnosis when complete |

## Out of scope

- Deleting playbooks (keep as fallback through D07+)
- Dashboard UI showing Diagnosis badge (optional nice-to-have)
- RAG text

## Gate demo

1. `flow-broken` + `full` → Copy shows config recreate / CM fix path — **not** failed `resources_list` inventory  
2. `flow-degraded` 0/0 + `full` → `oc scale sts/...` — **not** `deploy/`  
3. Force inconclusive Snapshot → legacy playbook path still works  
4. Mode `off` regression unchanged

## Tests

`tests/diagnostic/d05/` + update phase11 suggestion tests with mode matrix
