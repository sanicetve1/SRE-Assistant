# AE2 — Test cases

`tests/app_card_enrichment/ae2/test_pod_basics.py`

| ID | Scenario | Expected |
|----|----------|----------|
| TC-AE2-01 | Pod with resources.requests/limits (camelCase) | cpu/mem request+limit parsed |
| TC-AE2-02 | Pod with snake_case `container_statuses` + `restart_count` | restarts parsed |
| TC-AE2-03 | Container `last_state.terminated` OOMKilled exit 137 | `last_terminated == "OOMKilled (exit 137)"` |
| TC-AE2-04 | Status-only container (no spec) | still produces `ContainerResources` with restarts |
| TC-AE2-05 | Pod phase/ready/node mapping | correct |
| TC-AE2-06 | `build_rollout` Deployment 2/2 | desired=2, ready=2, detail up to date |
| TC-AE2-07 | `build_rollout` StatefulSet 0 replicas | detail "scaled to 0" |
| TC-AE2-08 | `build_rollout` updated < desired | detail "rollout in progress" |
| TC-AE2-09 | `build_rollout(None, None)` | returns `None` |
| TC-AE2-10 | Scanner flag off | `enrichment is None` |
| TC-AE2-11 | Scanner flag on | `enrichment.pods` populated + rollout set |
