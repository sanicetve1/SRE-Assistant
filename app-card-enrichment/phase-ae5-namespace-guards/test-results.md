# AE5 — Test results

## 2026-07-17 — PASSED

```
pytest tests/app_card_enrichment/ae5 -q
9 passed
```

Full suite: `306 passed` (was 297; +9 AE5). No existing tests changed.

Covered: ResourceQuota/LimitRange groups (ok/not_used/rbac_denied) with detail,
node conditions (Ready / MemoryPressure / denied → rbac_denied + empty), events
timeline newest-first + capped, scanner flag-on end-to-end (quota + limitrange +
nodes_state rbac_denied + events).
