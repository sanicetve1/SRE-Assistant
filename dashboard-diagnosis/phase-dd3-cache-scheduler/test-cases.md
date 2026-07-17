# DD3 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-DD3-01 | First request, empty cache | scans, stores cache |
| TC-DD3-02 | Second request, fresh cache | returns cache, no new scan |
| TC-DD3-03 | `?refresh=true` | forces new scan, updates cache |
| TC-DD3-04 | Two concurrent requests | single scan runs (single-flight) |
| TC-DD3-05 | Background task, interval > 0 | scan runs on schedule, cache updated |
| TC-DD3-06 | Interval `0` | no background task; live scan per request |
| TC-DD3-07 | Cluster unreachable in scheduled scan | keeps last cache, logs warning |
| TC-DD3-08 | `POST /api/apps/scan` | returns fresh report + updates timestamp |
