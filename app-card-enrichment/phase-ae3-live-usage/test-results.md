# AE3 — Test results

## 2026-07-17 — PASSED

```
pytest tests/app_card_enrichment/ae3 -q
10 passed
```

Full suite: `284 passed` (was 274; +10 AE3). No existing tests changed.

Covered: CPU/mem quantity parsing (nano/milli/cores, Ki/Mi/Gi/bytes), `compute_pct`
(limit, request fallback, none), `merge_usage` percentages, `build_app_metrics`
aggregate, RBAC-denied metrics → `rbac_denied`, missing method / 404 → `no_metrics`,
`list_pod_metrics` 403 raises `AccessDeniedError`, scanner flag-on end-to-end usage.
