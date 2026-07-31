# Phase 9 — Deterministic Investigation Engine (vertical slices)

Build one detector at a time. Each slice must pass tests before the next starts.

**Rules for every slice**
- Reuse cause catalog + scorer + evidence model
- No UI changes
- No breaking API contract changes
- Backward compatible; flag-gated where needed (`DASHBOARD_DIAGNOSIS`)
- Unit + integration tests
- Short README under `phases/`

## 9A — Core Failure Detection

| Slice | Goal |
|-------|------|
| **9A.1** | Selector mismatch (Service selector vs Pod / workload labels) |
| **9A.2** | Route admitted reason (router reject message) |
| **9A.3** | targetPort ↔ containerPort mismatch |
| **9A.4** | OOMKilled (exit 137) first-class symptoms |
| **9A.5** | Exit code classification in evidence / scoring |

## Later (not this sprint)

- **9B** Workload ownership / scheduling depth
- **9C** Explainability surface
- **9D** Investigation graph
