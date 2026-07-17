# Phase AE4 — Resource inventory (ConfigMaps / Secrets / PVCs / HPA)

> **Status:** PASSED (2026-07-17)
> **Depends on:** AE1 access model + AE3 context/read bundle
> **Unlocks:** AE6 resource chips
> **Flag:** `APP_CARD_ENRICHMENT` (default `false`)

## Goal

List **only the OCP resources this app actually uses**, resolved from its pod
specs and workload — with explicit `not_used` and `rbac_denied` states so every
kind is accounted for.

- **ConfigMaps / Secrets** — referenced via volumes, `envFrom`, `env.valueFrom`, `imagePullSecrets`.
- **PVCs** — referenced via volumes `persistentVolumeClaim.claimName` (with Bound status + size).
- **HPA** — whose `scaleTargetRef` points at this app's workload (min→max).

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| AE4.1 | Client reads | `app/connection/client.py` | `list_config_maps`, `list_secrets`, `list_persistent_volume_claims`, `list_horizontal_pod_autoscalers` |
| AE4.2 | Reference resolver | `app/scanner/enrichment/references.py` | `referenced_names(pods)` → configmaps/secrets/pvcs sets (both key casings) |
| AE4.3 | Group builder + wiring | `app/scanner/enrichment/resources.py`, `context.py`, `builder.py` | build `ResourceGroup`s; fetch lists once per namespace |

## States per kind

| Situation | `ResourceGroup.state` | UI |
|-----------|-----------------------|----|
| App references ≥1, read ok | `ok` + items | chips |
| Read ok, app references none | `not_used` | "Not used" |
| Read denied (RBAC) | `rbac_denied` | "Access denied (RBAC)" |
| Client can't read / error | `unavailable` | "Unavailable" |

## Out of scope

- ResourceQuota/LimitRange, node conditions, events timeline (AE5)
- Frontend (AE6)

## Gate demo

1. `pytest tests/app_card_enrichment/ae4` green.
2. A pod mounting `payments-config` + `payments-db` lists exactly those.
3. Unreferenced kind → `not_used`; denied list → `rbac_denied`.
4. HPA targeting the workload appears with min→max; otherwise `not_used`.
