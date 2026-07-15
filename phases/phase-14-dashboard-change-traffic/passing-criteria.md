# Phase 14 — Passing criteria

- [x] App report includes `change_context` (replicas, image, rollout, change-cause)
- [x] Optional route HTTP probe with env toggle and bounded timeout
- [x] `traffic` hop in app flow tree when probe enabled
- [x] `flow-degraded` shows warn on traffic hop with mock/live probe
- [x] `failing_since` on failing apps via change_context
- [x] `http_degraded` badge when traffic fails but pods pass
- [x] `tests/phase14/` passes; full regression green
