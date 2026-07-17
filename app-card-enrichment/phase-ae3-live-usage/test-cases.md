# AE3 — Test cases

`tests/app_card_enrichment/ae3/test_usage.py`

| ID | Scenario | Expected |
|----|----------|----------|
| TC-AE3-01 | `parse_cpu_millicores("250m")` | 250 |
| TC-AE3-02 | `parse_cpu_millicores("1")` (cores) | 1000 |
| TC-AE3-03 | `parse_cpu_millicores("500000000n")` | 500 |
| TC-AE3-04 | `parse_mem_bytes("128Mi")` | 134217728 |
| TC-AE3-05 | `parse_mem_bytes("1Gi")` | 1073741824 |
| TC-AE3-06 | `compute_pct(usage, limit)` | rounded % |
| TC-AE3-07 | `compute_pct` no limit, has request | uses request |
| TC-AE3-08 | `compute_pct` neither | None |
| TC-AE3-09 | `merge_usage` sets usage + pct on container | correct |
| TC-AE3-10 | `build_app_metrics` aggregates | cpu/mem totals + pct, pod_count |
| TC-AE3-11 | metrics denied → pods `rbac_denied` | no usage |
| TC-AE3-12 | metrics absent → `no_metrics` | no crash |
| TC-AE3-13 | `list_pod_metrics` 403 → AccessDeniedError | raised |
| TC-AE3-14 | scanner flag on w/ metrics → usage present | pct set |
