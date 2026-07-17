# DD2 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-DD2-01 | Card with `complete` diagnosis | verdict line + hop trace + plan visible |
| TC-DD2-02 | Failing hop highlighted | `failing_hop` row visually marked |
| TC-DD2-03 | Copy button on an operator action | copies command to clipboard |
| TC-DD2-04 | Card with `needs_probe` | Investigate CTA shown, no full plan |
| TC-DD2-05 | Card with `inconclusive` | "could not determine" + Investigate CTA |
| TC-DD2-06 | Card without diagnosis | renders as before (no new block) |
| TC-DD2-07 | Click Investigate | chat opened, `pendingDiagnosisSeed` includes diagnosis |
| TC-DD2-08 | Served HTML after rebuild | contains new render hook markers |
