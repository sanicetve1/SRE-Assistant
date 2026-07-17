# D07 — Test cases

| ID | Case | Expected |
|----|------|----------|
| TC-D07-01 | Mixed-namespace events | Neighbor app events excluded |
| TC-D07-02 | Label app=flow-degraded only | Snapshot pods only that app |
| TC-D07-03 | FailedMount fixture | cause `volume_mount_failed` (or agreed id) |
| TC-D07-04 | OOMKilled fixture | cause `oom_killed` |
| TC-D07-05 | Pending Unschedulable | cause `pod_unschedulable` |
| TC-D07-06 | Tier-1 suite | Still green |
| TC-D07-07 | Strict scope off | Legacy inclusion behavior (documented) |
