# D05 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-D05-01 | full + scaled_to_zero STS | suggest `oc scale sts/` |
| TC-D05-02 | full + config_key_missing | suggest recreate pods / config fix; no deploy inventory leftover as #1 |
| TC-D05-03 | full + inconclusive | legacy suggestions |
| TC-D05-04 | gather + complete diagnosis | legacy suggestions (binding off) |
| TC-D05-05 | off | legacy only |
| TC-D05-06 | confidence below threshold | treat as inconclusive |
| TC-D05-07 | LLM packet includes ruled_out | present in injected context |
