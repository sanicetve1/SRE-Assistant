# AE4 — Passing criteria

- [ ] `referenced_names` finds configmaps/secrets from volumes, `envFrom`, `env.valueFrom`, `imagePullSecrets` (camelCase + snake_case).
- [ ] `referenced_names` finds PVC claim names from volumes.
- [ ] ConfigMap/Secret/PVC groups list only referenced items; unreferenced → `not_used`.
- [ ] PVC item detail shows Bound status + size.
- [ ] HPA group lists HPAs whose `scaleTargetRef` matches the workload; else `not_used`.
- [ ] Denied list read → group `rbac_denied`; missing client method → `unavailable`.
- [ ] Client read methods raise typed errors (mapped by `_map_api_exception`).
- [ ] Scanner flag on → `enrichment.resources` populated; flag off → `enrichment is None`.
- [ ] Full suite green.
