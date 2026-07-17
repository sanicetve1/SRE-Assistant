# AE4 — Test cases

`tests/app_card_enrichment/ae4/test_resources.py`

| ID | Scenario | Expected |
|----|----------|----------|
| TC-AE4-01 | Pod volume configMap + secret | both in referenced sets |
| TC-AE4-02 | `envFrom` configMapRef/secretRef (snake_case) | referenced |
| TC-AE4-03 | `env.valueFrom` keyRefs | referenced |
| TC-AE4-04 | `imagePullSecrets` | secret referenced |
| TC-AE4-05 | Pod PVC volume claimName | pvc referenced |
| TC-AE4-06 | ConfigMap group ok with referenced item | items listed |
| TC-AE4-07 | Secret group, none referenced | `not_used` |
| TC-AE4-08 | PVC group detail Bound + size | detail "Bound · 5Gi" |
| TC-AE4-09 | Group read denied | `rbac_denied` |
| TC-AE4-10 | Group client missing method | `unavailable` |
| TC-AE4-11 | HPA targeting workload | listed min→max |
| TC-AE4-12 | HPA not targeting | `not_used` |
| TC-AE4-13 | scanner flag on → resources present | ConfigMap/Secret/PVC/HPA groups |
