# AE3 — Passing criteria

- [ ] `parse_cpu_millicores` handles `n`, `u`, `m`, and cores.
- [ ] `parse_mem_bytes` handles Ki/Mi/Gi and decimal/bytes.
- [ ] `compute_pct` uses limit, falls back to request, returns `None` when neither.
- [ ] `merge_usage` sets `cpu_usage`/`mem_usage`/`cpu_pct`/`mem_pct` on matching containers.
- [ ] `build_app_metrics` aggregates usage + limits across pods; sets `pod_count`.
- [ ] metrics read denied → all pods + app `metrics_state = rbac_denied`; no usage.
- [ ] metrics absent (missing method / error) → `metrics_state = no_metrics`; no crash.
- [ ] `list_pod_metrics` raises `AccessDeniedError` on 403 and `ClusterUnavailableError` otherwise.
- [ ] Scanner flag on with metrics → enrichment pods have usage; flag off → `enrichment is None`.
- [ ] Full suite green.
