# D01 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-D01-01 | Import public types | No error |
| TC-D01-02 | Diagnosis requires schema_version | Validation / typed construction works |
| TC-D01-03 | Hop order constant length ≥ 6 | Includes route…pods |
| TC-D01-04 | Mode unset | `off` |
| TC-D01-05 | Mode `shadow` parsed | `shadow` |
| TC-D01-06 | Mode garbage | Falls back `off` |
| TC-D01-07 | Each Tier-1 fixture loads | JSON → Snapshot model |
| TC-D01-08 | Fixture `flow-broken-config` has app+namespace | Required fields set |
| TC-D01-09 | Full agent suite | Still passes (smoke import optional) |
