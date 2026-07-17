# Phase D06 — Dashboard hop seed

> **Depends on:** D03 (min); best after D05 for end-to-end value  
> **Unlocks:** Cheap skip of healthy hops; aligns chat with Apps dashboard  
> **Mode:** works in `shadow|gather|full` — does not require `full`

## Goal

Build `InvestigationSnapshot` from **AppFlowReport / investigate prompt context** when present so the engine **skips** Route/Service ok hops and starts at the first dashboard failure.

Chat-only investigates (no dashboard) keep using evidence-built snapshots.

## In scope

| Component | Change |
|-----------|--------|
| `snapshot.from_app_flow(report)` | Map hops, workload, insight, pods |
| Investigate handoff | Pass structured seed (prefer JSON/state over only prose prompt) |
| API/session optional | Attach `diagnosis_seed` on investigate without breaking clients |
| Walker | Consume seeded hop statuses |

## Design constraint (non-breaking)

- Existing investigate **string prompt** must keep working (regex/parse seed from “Workload context: …” + failing hops as today).
- Prefer additive structured field later; prose parse is v1 adapter.

## Out of scope

- Replacing AppFlowScanner
- Cluster-wide insights (agent Phase 15)

## Gate demo

1. Dashboard Investigate on `flow-degraded` → Snapshot hops match card; engine skips ok Route  
2. Plain chat “investigate flow-broken” without seed → still diagnoses via tools (D04)  
3. Shadow logs show `seed=dashboard` vs `seed=evidence`

## Tests

`tests/diagnostic/d06/` — from_app_flow mapping; prose fallback parse
