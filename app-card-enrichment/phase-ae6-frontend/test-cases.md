# AE6 — Test cases

`tests/app_card_enrichment/ae6/test_frontend.py`

| ID | Scenario | Expected |
|----|----------|----------|
| TC-AE6-01 | served `/` HTML | contains `renderCardEnrichment` |
| TC-AE6-02 | served `/` HTML | contains `card-enrichment`, `cap-fill`, `enr-chip` |
| TC-AE6-03 | served `/` HTML | click-ignore includes `.card-enrichment` |
| TC-AE6-04 | `/api/apps/flows` with flag on (fake client) | app has `enrichment` in JSON |
