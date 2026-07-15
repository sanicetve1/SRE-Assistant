# Phase 13 — Passing criteria

- [x] `AppFlowHop` includes `evidence` and `commands` for fail/warn hops (pass hops may be empty)
- [x] `AppFlowReport` includes optional `insight` one-liner for failing apps
- [x] Scanner loads namespace events and attaches top warnings to relevant hops
- [x] `GET /api/apps/flows?filter=` supports `all`, `failing`, `routes`, `demo`
- [x] Dashboard Apps tab: filter bar (All / Failing / Routes / Demo)
- [x] Fail/warn hops expand to show evidence list + copy buttons for `oc` commands
- [x] Insight line visible on failing app cards
- [x] `tests/phase13/` passes; full regression green
