# AE1 — Test cases

`tests/app_card_enrichment/ae1/test_access_model.py`

| ID | Scenario | Expected |
|----|----------|----------|
| TC-AE1-01 | Build `AppEnrichment` with nested pods/resources; `model_dump()` | round-trips, no error |
| TC-AE1-02 | `AppFlowReport(...)` without enrichment | `.enrichment is None` |
| TC-AE1-03 | `AppFlowReport(..., enrichment=AppEnrichment(...))` dump | `dumped["enrichment"]` present |
| TC-AE1-04 | `guarded_call(lambda: [1,2])` | `("ok", [1,2])` |
| TC-AE1-05 | `guarded_call` raising `AccessDeniedError` | state `rbac_denied`, data `None` |
| TC-AE1-06 | `guarded_call` raising `ClusterUnavailableError` | state `unavailable` |
| TC-AE1-07 | `guarded_call` raising generic `Exception` | state `unavailable`, no raise |
| TC-AE1-08 | `guarded_call(None)` (missing method) | state `unavailable`, no raise |
| TC-AE1-09 | `APP_CARD_ENRICHMENT` unset via `_env` | parses to false |
| TC-AE1-10 | `ResourceGroup(state="not_used")` | valid; items empty |
