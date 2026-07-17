# App Card Enrichment — Build Order

```mermaid
flowchart LR
  AE1[AE1 Access model + schema]
  AE2[AE2 Pod basics + rollout]
  AE3[AE3 Live usage + warn bars]
  AE4[AE4 Resource inventory]
  AE5[AE5 Namespace guards]
  AE6[AE6 Frontend]
  AE7[AE7 UI App/Platform split]
  AE8[AE8 NetworkPolicy + PDB]
  AE9[AE9 Route SCC SA]
  AE10[AE10 Coverage + checkpoint]

  AE1 --> AE2 --> AE3 --> AE4 --> AE5 --> AE6 --> AE7 --> AE8 --> AE9 --> AE10
```

Each phase is split into small, independently testable steps. Run `pytest` after every step; move to the next phase only when the whole suite is green.

## Step breakdown

| Step | Change | Flag / risk |
|------|--------|-------------|
| AE1.1 | `app/schemas/app_resources.py` — access states + enrichment schema | Additive library |
| AE1.2 | `enrichment: AppEnrichment \| None = None` on `AppFlowReport` | Additive, default `None` |
| AE1.3 | `APP_CARD_ENRICHMENT` flag (default off) + `.env.example` | Config only |
| AE1.4 | `app/scanner/enrichment/access.py` — `guarded_call()` classifier | Library only |
| AE2.1 | `pod_basics.py` — requests/limits + restarts/OOM per container/pod | Pure mapper |
| AE2.2 | `rollout.py` — workload rollout status | Pure mapper |
| AE2.3 | Scanner wires pod basics + rollout into `enrichment` when flag on | Gated |
| AE3.1 | `OCPClient.list_pod_metrics()` (metrics.k8s.io) + quantity parsing | Read-only add |
| AE3.2 | Merge usage into containers; compute `cpu_pct`/`mem_pct`; aggregate app metrics | Pure |
| AE3.3 | Scanner adds live usage; rbac_denied / no_metrics states | Gated |
| AE4.1 | `OCPClient` list methods: config maps, secrets, PVCs, HPAs | Read-only add |
| AE4.2 | `references.py` — which ConfigMaps/Secrets/PVCs/HPAs the app uses | Pure |
| AE4.3 | Scanner builds `ResourceGroup`s (ok / not_used / rbac_denied) | Gated |
| AE5.1 | `OCPClient` list methods: resource quotas, limit ranges | Read-only add |
| AE5.2 | Node conditions for the app's nodes + events timeline mapper | Pure |
| AE5.3 | Scanner adds namespace guards + node conditions + timeline | Gated |
| AE6.1 | `renderCardEnrichment()` + CSS (capacity bars, pod rows, chips) | Frontend only |
| AE6.2 | Enable `APP_CARD_ENRICHMENT`, rebuild image, UI checkpoint | Ops toggle |

## Dependency rules

1. **Schema before producers**: AE1 defines the shape everything else fills.
2. **Free data before API calls**: AE2 uses data already fetched; AE3+ add new reads.
3. **Backend before frontend**: AE6 only renders what AE2–AE5 produce.
4. **No API contract break**: `enrichment` is additive/optional; existing clients ignore it.
5. **Graceful degradation is mandatory**: every new read goes through `guarded_call()`; missing client method, RBAC, or unreachable API must never raise into the scan.

## Phase gates

| Phase | Gate to proceed | Default after gate |
|-------|-----------------|--------------------|
| AE1 | Schemas round-trip; classifier maps `ok`/`rbac_denied`/`unavailable`/`not_used`; flag off | `APP_CARD_ENRICHMENT=false` |
| AE2 | Requests/limits/restarts/OOM/rollout parsed; scanner off = report unchanged | flag off |
| AE3 | Usage % correct; denied → `rbac_denied`; 404/absent → `no_metrics`; no crash | flag off |
| AE4 | Only referenced resources listed; not-used + rbac states correct | flag off |
| AE5 | Quota/LimitRange/node/timeline populated or gracefully degraded | flag off |
| AE6 | Card renders capacity bars + pod rows + resource chips; RBAC/not-used visible | flag on for testing |
| AE7 | App vs Platform collapsible sections; summary chips | frontend only |
| AE8 | NetworkPolicy + PDB on platform section | flag off |
| AE9 | Route/TLS + SCC + ServiceAccount | flag off |
| AE10 | StorageClass on PVC + coverage footer + rebuild | flag on for testing |

## Risk controls

| Risk | Mitigation |
|------|------------|
| Break existing dashboard | `enrichment` attached only when flag on; off = byte-identical report |
| Slow scan from extra API calls | Reads are per-namespace list calls (same pattern as existing scan); all guarded + best-effort |
| Older/mock client lacks new method | Scanner uses `getattr(client, name, None)`; missing → `unavailable`, never raises |
| Metrics-server not installed | `list_pod_metrics` classifies 404/503 as `no_metrics`, not an error |
| Namespaced user cannot read nodes | Node conditions degrade to `rbac_denied` |

## Future enhancements (later)

| ID | Name | Intent |
|----|------|--------|
| AE7 | Historical usage sparkline | Trend CPU/mem across scans |
| AE8 | Right-sizing hints | Suggest requests/limits from observed usage |
| AE9 | NetworkPolicy / ServiceAccount / RBAC map | Extend inventory to security posture |
