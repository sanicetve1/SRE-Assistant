# App Card Enrichment Track (AE)

> **Status:** AE1–AE10 built and tested — collapsible App/Platform sections + platform metrics
> **Depends on:** working dashboard (`AppFlowScanner`) + connection layer (`OCPClient`)
> **Does not replace:** the Route→Service→Endpoints→Pods→Nodes hop tree or the DD diagnosis — it **adds** metrics + resource inventory to every app card
> **Related:** [BUILD-ORDER.md](BUILD-ORDER.md) · dashboard-diagnosis [README.md](../dashboard-diagnosis/README.md)

## Why this track exists

Today an app card shows the connectivity hop tree (Route → Service → Endpoints → Pods → Nodes) and, when `DASHBOARD_DIAGNOSIS` is on, a root-cause verdict. It does **not** show:

- **Pod-level capacity** — CPU/memory *used vs allocated* (requests/limits), restarts, OOM kills.
- **App-level capacity** — aggregate usage across the app's pods, with a warn bar.
- **The full OCP resource inventory the app uses** — ConfigMaps, Secrets, PVCs, HPA, ResourceQuota, LimitRange, plus workload rollout status, node conditions, and an events timeline.

This track makes each app card a **complete operational snapshot** of the app: every relevant OCP resource and metric, shown per app.

## Build-for-real-cluster principle

We do **not** build to what the sandbox happens to expose. We build for a fully working OCP cluster and then degrade gracefully:

| Situation | Card shows |
|-----------|-----------|
| Metric/resource readable | the real value (with a warn bar for usage) |
| Read blocked by RBAC (401/403) | **"Access denied (RBAC)"** |
| Metrics API absent / unreachable | **"Metrics unavailable"** |
| Resource type not referenced by this app | **"Not used"** |

Every card therefore accounts for *all* OCP resource types — either with data, or with an explicit "not used" / "access denied" state. No silent gaps.

## Non-breaking build principle

The whole track hides behind **one flag**:

| Flag | Default | Effect when on |
|------|---------|----------------|
| `APP_CARD_ENRICHMENT` | `false` | Scanner attaches `enrichment` (metrics + resource inventory) to each `AppFlowReport` |

When off, `AppFlowReport.enrichment` stays `None` and the report is byte-identical to today. Rollback = turn the flag off.

## What the card will contain (target)

```text
App: payments  [Deployment · rollout 2/2 updated]        [pass]
 ├─ Route / Service / Endpoints / Pods / Nodes  (existing hop tree)
 ├─ Root cause verdict (existing DD diagnosis, if on)
 ├─ Capacity (app)     CPU ▓▓▓▓▓░░ 62%  ·  Mem ▓▓▓▓▓▓▓ 88%   (used / allocated)
 ├─ Pods
 │    payments-1  Running ✓  CPU 61% Mem 74%  restarts 0
 │    payments-2  Running ✓  CPU 63% Mem 91%  restarts 3 (OOMKilled)
 ├─ Resources
 │    ConfigMap: payments-config          Secret: payments-db (Access denied — RBAC)
 │    PVC: payments-data (Bound 5Gi)       HPA: 2→5 (cpu 80%)
 │    ResourceQuota: team-quota            LimitRange: not used
 └─ Nodes / Events timeline
```

## Phase map (summary)

| Phase | Name | Breaks prod? | Gate |
|-------|------|--------------|------|
| [AE1](phase-ae1-access-model/) | Access model + schemas + flag | No (flag off, additive schema) | Schemas round-trip; classifier maps RBAC/unavailable/not_used |
| [AE2](phase-ae2-pod-basics/) | Pod requests/limits + restarts/OOM + rollout | No (flag off) | Free pod data populated from data scanner already has |
| [AE3](phase-ae3-live-usage/) | Live usage (metrics.k8s.io) + warn-bar % + RBAC/no-metrics | No (flag off) | Usage % computed; denied → rbac_denied; no metrics-server → metrics unavailable |
| [AE4](phase-ae4-resource-inventory/) | ConfigMaps/Secrets/PVCs/HPA (used/not_used/rbac) | No (flag off) | Only resources the app references; denied and not-used states |
| [AE5](phase-ae5-namespace-guards/) | ResourceQuota/LimitRange + node conditions + events timeline | No (flag off) | Namespace guards + node health + timeline populated/graceful |
| [AE6](phase-ae6-frontend/) | Frontend render + enable flag + rebuild + UI checkpoint | No (renders only when `enrichment` present) | Card shows capacity bars, pod rows, resource chips |
| [AE7](phase-ae7-ui-sections/) | Collapsible **App metrics** vs **Platform context** sections | No (frontend only) | Two collapse panels + summary chips |
| [AE8](phase-ae8-network-pdb/) | NetworkPolicy + PDB platform groups | No (flag off) | Policies selecting app pods; PDB for workload |
| [AE9](phase-ae9-route-scc-sa/) | Route/TLS + SCC + ServiceAccount summary | No (flag off) | TLS on route; SCC annotation; SA RoleBindings |
| [AE10](phase-ae10-coverage/) | PVC StorageClass detail + coverage footer + rebuild | No | Honest checked/not-checked footer on card |

## What we reuse (do not rewrite)

| Existing asset | Role |
|----------------|------|
| `AppFlowScanner._build_app` | The single wiring point; enrichment attached here behind the flag |
| `OCPClient` (`app/connection/client.py`) | Extended with new read-only list methods + metrics read |
| `AccessDeniedError` / `ClusterUnavailableError` | Mapped to `rbac_denied` / `unavailable` access states |
| `matched_pods`, `workload`, `app_events` | Already parsed in `_build_app`; reused for free pod data |
| Warn-bar / chip CSS pattern from DD cards | Extended for capacity bars + resource chips |

## Folder layout

```text
app-card-enrichment/
  README.md                 ← this file
  BUILD-ORDER.md            ← dependencies + gates
  phase-ae1-access-model/
  phase-ae2-pod-basics/
  phase-ae3-live-usage/
  phase-ae4-resource-inventory/
  phase-ae5-namespace-guards/
  phase-ae6-frontend/
```
