# D06 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-D06-01 | AppFlowReport flow-broken | endpoints/pods fail reflected in Snapshot |
| TC-D06-02 | Seed + STS 0/0 | diagnose → scaled_to_zero without MCP |
| TC-D06-03 | All hops ok | healthy |
| TC-D06-04 | Prose workload context parse | kind+replicas extracted |
| TC-D06-05 | Seed flag false | evidence-only builder used |
