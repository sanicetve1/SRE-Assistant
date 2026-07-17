# AE4 — Test results

## 2026-07-17 — PASSED

```
pytest tests/app_card_enrichment/ae4 -q
13 passed
```

Full suite: `297 passed` (was 284; +13 AE4). No existing tests changed.

Covered: reference resolution from volumes / envFrom / valueFrom / imagePullSecrets /
PVC claims (camelCase + snake_case); ConfigMap/Secret/PVC groups ok/not_used; PVC
Bound+size detail; RBAC-denied group; missing client method → unavailable; HPA
targeting vs not targeting the workload; scanner flag-on end-to-end inventory.
