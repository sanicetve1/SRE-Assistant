# Phase 14 — Dashboard change & traffic layer

> **Depends on:** Phase 13 (hop evidence model)
> **Unlocks:** Phase 15 (cluster insights)

## Goal

Answer **“What changed?”** and **“Are users actually getting errors?”** on the Apps dashboard.

## In scope

| Component | Notes |
|-----------|-------|
| Workload context | Deployment/StatefulSet replicas, last rollout time, `change-cause`, image tag |
| Route HTTP probe | Optional `GET` to route host; sample for round-robin (e.g. `flow-degraded`) |
| New hop | `Route traffic` — `3/5 OK (2× HTTP 500)` warn/fail |
| Failing since | Heuristic from pod `lastTransitionTime` or oldest Warning event |
| API | `GET /api/apps/flows?probe=true` (env-gated, bounded timeout) |
| UI | Change banner on app card; traffic hop in tree; “HTTP degraded” badge |

## Out of scope

- Prometheus / metrics
- Historical charts
- Continuous probing / alerting

## Gate demo

1. `flow-broken` shows last rollout / revision context
2. `flow-degraded` shows **Route traffic** warn despite green Pods hop
3. Probe timeout does not break dashboard load

## Tests

`tests/phase14/` — TC-146+
