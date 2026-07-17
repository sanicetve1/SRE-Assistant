# AE6 — Test results

## 2026-07-17 — PASSED

```
pytest tests/app_card_enrichment -q   → 56 passed
pytest -q                             → 308 passed
```

- Served-HTML markers present: `renderCardEnrichment`, `card-enrichment`, `cap-fill`,
  `enr-chip`, `Access denied (RBAC)`, `Metrics unavailable`, `.closest(".card-enrichment")`.
- Image `ocp-agent:phase7` rebuilt; `ocp-agent-phase7` recreated and healthy.
- Live `/api/apps/flows?refresh=true` returns `enrichment` per app:
  - `app_metrics.metrics_state = ok`, ResourceQuota + LimitRange listed with detail,
    ConfigMap/Secret/PVC/HPA `not_used` for the sampled app.
  - Graceful states verified end-to-end (not_used / ok) against the real cluster.

Manual UI checkpoint: open http://localhost:8000/ → app cards show Rollout, Capacity
(warn bars), Pods, Resources chips, Nodes, and Recent events sections.
