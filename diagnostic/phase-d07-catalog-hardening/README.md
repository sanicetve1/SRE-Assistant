# Phase D07 — Catalog hardening & evidence scoping

> **Depends on:** D05 (binding); D06 recommended  
> **Unlocks:** Production-quality cause coverage; safer multi-app namespaces  
> **Mode:** additive under `gather`/`full`

## Goal

Make the engine **trustworthy in shared namespaces** and expandable:

1. **Hard scope filter** — events/pods/facts not matching app label/owner never enter Snapshot.
2. **Expand catalog** to ≥ 12 tested CauseIds (Pending, OOM, FailedMount, progress deadline, route missing, …).
3. **Document** CauseId ↔ legacy playbook id map; playbooks become thin fallback only.

## In scope

| Component | Change |
|-----------|--------|
| `scope.py` | Filter evidence by app / owner references |
| Catalog v1.1 | Additional causes + fixtures |
| Neighbor regression | Explicit tests: flow-broken events must not appear in flow-degraded Snapshot |
| Playbook bridge | Optional: map old playbook ids to CauseIds for fallback messaging |

## Out of scope

- D08 probe adapters (metrics/node MCP)
- RAG
- Verify-after-fix

## Gate demo

1. Investigate flow-degraded in namespace with flow-broken → Evidence/Diagnosis never cites flow-broken ConfigMap  
2. New causes covered by fixtures  
3. `full` mode still correct on Tier-1 demos

## Tests

`tests/diagnostic/d07/` — scoping + new causes
