# Platform Capacity (Option C) — Build Order

```mermaid
flowchart LR
  C1[C1 Node capacity contracts + reads]
  C2[C2 Namespace headroom + panel UI]
  C3[C3 Pull-secret detection + cause]
  C4[C4 LimitRange actual values]

  C1 --> C2
  C3
  C4
```

C1 → C2 is a hard dependency (headroom aggregation consumes the parsed node capacity from C1). **C3** (pull-secret) and **C4** (LimitRange values) are independent of C1/C2 and of each other, so they can land in any order. Recommended order is C1 → C2 → C3 → C4 (highest-value scheduling story first, then the two smaller wins).

Each phase is split into small, independently testable steps. Run `pytest` after every step; move on only when the whole suite is green.

## Step breakdown

| Step | Change | Flag / risk |
|------|--------|-------------|
| C1.1 | `app/schemas/app_resources.py` — add `NodeCapacity` (name, `cpu_capacity`/`cpu_allocatable`/`mem_capacity`/`mem_allocatable`) + optional capacity fields on `NodeCondition` | Additive library, optional fields |
| C1.2 | `app/scanner/enrichment/namespace_guards.py` — pure `build_node_capacity(read)` parsing `status.capacity`/`status.allocatable`; reuse the AE3 CPU/mem quantity parser | Library only |
| C1.3 | `app/scanner/app_flows.py` — read `ctx.reads["_nodes"]` for capacity (no new API call); optional richer `_hop_nodes` detail | Gated by existing `enrich_ctx` |
| C2.1 | `app/schemas/apps.py` — add `NamespaceCapacity` + `capacity` field on `NamespacePlatformSummary`; optional `cluster_capacity` on `AppFlowsReport` | Additive, default `None` |
| C2.2 | `_build_namespace_platform_summary` — aggregate allocatable (from C1 nodes) vs summed pod requests → headroom; count `Pending`/`FailedScheduling` pods | Off = summary unchanged |
| C2.3 | `index.html` — `renderNamespacePlatform` adds a "Scheduling headroom" group; `filterPlatformForApp` surfaces a capacity chip only when a pod is unschedulable for resources | Frontend only |
| C2.4 | (optional) `app/diagnostic/` — feed headroom into a `pod_unschedulable` / capacity signal on `PlatformSnapshot` | Gated by `DIAGNOSTIC_PLATFORM_CAUSES` |
| C3.1 | `references.py` — `referenced_names()` returns a distinct `pull_secrets` set (in addition to `secrets`) | Pure, additive key |
| C3.2 | `resources.py` — `_secret_detail` / `build_resource_groups` special-case `kubernetes.io/dockerconfigjson`; flag missing/invalid pull secret | Pure |
| C3.3 | `app/diagnostic/types.py` — `image_pull_secret_missing` field on `PlatformSnapshot` + new `CauseId`; `platform_snapshot.py` sets it; `causes_v2.py` scorer + `CauseEntry` | Gated by flag |
| C3.4 | `index.html` — `filterPlatformForApp` surfaces the pull-secret chip on `ImagePullBackOff`/`ErrImagePull` | Frontend only |
| C4.1 | `namespace_guards.py` — `_limitrange_detail()` emits real `default`/`defaultRequest`/`min`/`max` per type instead of only the type name | Pure |
| C4.2 | `index.html` — `renderNamespacePlatformGroup` renders the richer LimitRange detail (chip already titled "LimitRange (defaults per container)") | Frontend only |

## Dependency rules

1. **Schema before producers**: C1.1 / C2.1 define the shape before the aggregators fill it.
2. **Reuse existing reads before new API calls**: C1–C4 consume `ctx.reads` (`_nodes`, `Secret`, `LimitRange`, `ResourceQuota`) already fetched by `build_context`; **no** new `OCPClient` methods.
3. **Backend before frontend**: `index.html` renders only what `_build_namespace_platform_summary` / builders produce.
4. **No API contract break**: every schema addition is optional/additive; existing clients ignore it.
5. **Two-surface rule**: environment facts → namespace panel always; app-card chips → gated by `filterPlatformForApp` relevance only.

## Phase gates

| Phase | Gate to proceed | Default after gate |
|-------|-----------------|--------------------|
| **C1** | `NodeCapacity` parses `capacity`/`allocatable`; quantity parser handles `m`/`Ki`/`Mi`/`Gi`; flag off = report unchanged | flags off |
| **C2** | Namespace panel shows headroom (allocatable vs requested); capacity chip appears on an app card **only** when a pod is `Pending`/`FailedScheduling` for resources | flags off |
| **C3** | Private-registry pull + missing/invalid `dockerconfigjson` secret → `image_pull_secret_missing` root cause; healthy pull → no false positive | flag off |
| **C4** | Namespace panel shows real `default`/`defaultRequest`/`min`/`max`; empty spec → "None configured" | flags off |

## Risk controls

| Risk | Mitigation |
|------|------------|
| Break existing namespace panel / dashboard | All additions gated behind existing `enrich_ctx`; off = byte-identical `NamespacePlatformSummary` |
| Extra cluster reads slow the scan | Reuses `ctx.reads` fetched once per namespace; **zero** new API calls |
| Namespaced user cannot read nodes | Node capacity degrades to `rbac_denied`; headroom group shows "Access denied (RBAC)" |
| Headroom math misleads (requests ≠ usage) | Label the panel "scheduling headroom (requests vs allocatable)", not live usage; do not conflate with AE3 metrics |
| Pull-secret false positives | C3 flags only when the pull secret is referenced **and** absent/wrong-type, gated on `ImagePullBackOff`/`ErrImagePull` symptoms |
| App-card clutter | Capacity/pull-secret chips ride `filterPlatformForApp`; never shown unless they are the cause |

## Future (C5+)

| ID | Name | Intent |
|----|------|--------|
| C5 | Node taints / affinity mismatch | Explain `Pending` from taints/nodeSelector, not just raw capacity |
| C6 | Quota headroom trend | Track requested vs quota hard limits over scans |
| C7 | Registry reachability probe | Distinguish "bad secret" from "registry unreachable" for ImagePull failures |
