# AE1 — Test results

## 2026-07-17 — PASSED

```
pytest tests/app_card_enrichment/ae1 -q
11 passed
```

Full suite: `263 passed` (was 252; +11 AE1). No existing tests changed.

| ID | Result |
|----|--------|
| TC-AE1-01 round-trip enrichment | pass |
| TC-AE1-02 report enrichment None default | pass |
| TC-AE1-03 report enrichment present | pass |
| TC-AE1-04 guarded_call ok | pass |
| TC-AE1-05 guarded_call rbac | pass |
| TC-AE1-06 guarded_call unavailable | pass |
| TC-AE1-07 guarded_call generic exc | pass |
| TC-AE1-08 guarded_call missing method | pass |
| TC-AE1-09 flag defaults false | pass |
| TC-AE1-10 resource group not_used | pass |
| classify_error (extra) | pass |
