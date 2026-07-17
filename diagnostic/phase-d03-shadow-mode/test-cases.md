# D03 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-D03-01 | mode off + OCP evidence | diagnosis null |
| TC-D03-02 | mode shadow + empty pod fixture | diagnosis present |
| TC-D03-03 | mode shadow vs off same fixtures | final_answer equal |
| TC-D03-04 | mode shadow vs off | suggested_actions equal |
| TC-D03-05 | diagnose raises | answer still produced; diagnosis null or error status |
| TC-D03-06 | status clarifying | diagnosis skipped |
| TC-D03-07 | math profile | diagnosis skipped |
