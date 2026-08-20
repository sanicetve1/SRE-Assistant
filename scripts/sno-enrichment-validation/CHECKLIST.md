# Enrichment validation checklist (SNO)

Open the dashboard, select namespace **`sre-validate`**, refresh.

## SA0 — metrics / platform

| Check | Where | Pass? |
|-------|--------|-------|
| `metrics-probe` app appears | App list | ☐ |
| Live CPU and/or memory usage | App card enrichment / pod metrics | ☐ |
| Requests/limits visible | Pod capacity rows | ☐ |
| ResourceQuota used/hard bars | Namespace platform panel | ☐ |
| LimitRange defaults | Namespace platform panel | ☐ |
| NetworkPolicy count ≥ 1 | NS meta or traffic posture | ☐ |
| PVC chip for metrics-probe | App resources | ☐ |
| Route + traffic hop OK | Hops / probe | ☐ |

If metrics blank: confirm `APP_CARD_ENRICHMENT=true`, metrics-server (`oc adm top pods -n sre-validate`), and agent SA can `get/list pods.metrics.k8s.io`.

## SA1 — change / digest on fails

| Check | Where | Pass? |
|-------|--------|-------|
| `validate-crashloop` overall **fail** | App card | ☐ |
| Change line shows image and/or `@sha256:…` short digest | Change context on fail card | ☐ |
| `change-cause` or rollout age present | Same line | ☐ |
| Diagnosis root_cause ≈ `crash_loop` | Diagnosis block | ☐ |

## Optional agent analysis

| Check | Pass? |
|-------|--------|
| Run agent analysis on `validate-crashloop` → remediation plan with log/result steps | ☐ |

## Notes

- Healthy `metrics-probe` alone will look “quiet” on diagnosis (by design).
- Quota “empty looking” only if enrichment/RBAC off — not because SNO lacks APIs.
