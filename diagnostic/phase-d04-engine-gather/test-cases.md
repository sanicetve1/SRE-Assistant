# D04 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-D04-01 | gather + early LLM answer + needs_probe | pending_tool_calls set from engine |
| TC-D04-02 | gather + complete diagnosis | answer allowed |
| TC-D04-03 | gather + probe error once | not re-forced same args endlessly |
| TC-D04-04 | off + early answer | legacy force-gather behavior |
| TC-D04-05 | max probes exhausted | inconclusive; answer allowed |
| TC-D04-06 | iteration_count at max | no further force |
