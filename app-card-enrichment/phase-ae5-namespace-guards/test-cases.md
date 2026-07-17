# AE5 — Test cases

`tests/app_card_enrichment/ae5/test_namespace_guards.py`

| ID | Scenario | Expected |
|----|----------|----------|
| TC-AE5-01 | Quota group with items | ok + detail |
| TC-AE5-02 | Quota group empty | not_used |
| TC-AE5-03 | Quota read denied | rbac_denied |
| TC-AE5-04 | LimitRange group present | ok |
| TC-AE5-05 | Node conditions Ready node | ready True, no issues |
| TC-AE5-06 | Node with MemoryPressure | issue listed |
| TC-AE5-07 | Nodes read denied | nodes_state rbac_denied, empty list |
| TC-AE5-08 | build_events newest-first + cap | ordered, capped |
| TC-AE5-09 | scanner flag on → guards + nodes + events | populated |
