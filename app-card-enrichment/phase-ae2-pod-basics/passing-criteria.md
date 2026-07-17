# AE2 — Passing criteria

- [ ] `build_pod_metrics` returns name/phase/ready/node correctly for camelCase and snake_case pods.
- [ ] Container requests/limits parsed for cpu + memory.
- [ ] `restarts` and `last_terminated` ("OOMKilled (exit 137)") parsed from container status.
- [ ] Container present in status but not spec still yields a `ContainerResources` (restart info kept).
- [ ] `build_rollout` returns desired/ready/updated/available + a human `detail` for Deployment and StatefulSet; `None` when no workload.
- [ ] Scanner flag off → `enrichment is None`; flag on → `enrichment.pods` populated, `enrichment.rollout` set when workload present.
- [ ] Full suite green.
