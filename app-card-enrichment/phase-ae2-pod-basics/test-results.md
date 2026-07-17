# AE2 — Test results

## 2026-07-17 — PASSED

```
pytest tests/app_card_enrichment/ae2 -q
11 passed
```

Full suite: `274 passed` (was 263; +11 AE2). No existing tests changed.

All TC-AE2-01..11 pass (requests/limits, restarts, OOM last_terminated, status-only
container, pod identity, rollout up-to-date / scaled-to-0 / in-progress / none,
scanner flag off = None, scanner flag on = pods + rollout populated).
