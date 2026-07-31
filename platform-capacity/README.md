# Platform Capacity Track (Option C)

> **Status:** BUILT — C1–C4 implemented; enable `APP_CARD_ENRICHMENT` and/or `DIAGNOSTIC_PLATFORM_CAUSES` to activate
> **Depends on:** `AppFlowScanner` + enrichment context (`app/scanner/enrichment/context.py`), the namespace platform panel (`NamespacePlatformSummary`), and the PD diagnostic engine (`app/diagnostic/`)
> **Does not replace:** the Route→Service→Endpoints→Pods→Nodes hop tree, the DD diagnosis, or the AE enrichment inventory — it **adds** environment-capacity facts (node headroom, private-registry pull secrets, real LimitRange values) to the namespace panel and, when they are the cause, to the app card
> **Related:** [BUILD-ORDER.md](BUILD-ORDER.md) · platform-diagnosis [README.md](../platform-diagnosis/README.md) · app-card-enrichment [README.md](../app-card-enrichment/README.md)

## Why this track exists

The namespace-first dashboard already surfaces some Phase-A (environment setup) platform data in the namespace panel (`renderNamespacePlatform` in `app/web/static/index.html`): pod count, NetworkPolicy count, `ResourceQuota`, and `LimitRange`. But three high-value pieces of the "is this environment healthy and has room?" picture are still missing, weak, or shallow:

| # | Enhancement | Current state | Failure mode it explains |
|---|-------------|---------------|--------------------------|
| **C1–C2** | Node capacity + allocatable → scheduling headroom | **GAP** — `build_node_conditions()` in `app/scanner/enrichment/namespace_guards.py` reads only `Ready`/pressure conditions and never `status.capacity` / `status.allocatable`; `_hop_nodes` in `app/scanner/app_flows.py` prints node names only | Pod **Pending** / **FailedScheduling** / "namespace out of room" — the top scheduling failure the namespace panel currently cannot answer |
| **C3** | Pull-secret / private-registry detection | **WEAK** — `referenced_names()` in `app/scanner/enrichment/references.py` collects `imagePullSecrets` into the generic `secrets` set, but there is **no** special-casing of `kubernetes.io/dockerconfigjson` pull secrets in `build_resource_groups` / `_secret_detail` (`app/scanner/enrichment/resources.py`) | **ImagePullBackOff** / **ErrImagePull** from a private registry with a missing or invalid pull secret |
| **C4** | LimitRange actual values | **SHALLOW** — `build_limitrange_group()` → `_limitrange_detail()` in `app/scanner/enrichment/namespace_guards.py` shows only limit **types** (e.g. `"Container, Pod"`), not the actual `default` / `defaultRequest` / `min` / `max` values | Misconfigured / surprising defaults: pods getting requests/limits they never set, or being rejected by namespace `min`/`max` |

This track closes those three gaps so the namespace panel can answer **"is this environment full, correctly wired for image pulls, and applying the limits I expect?"** — and so the deterministic engine can name capacity/pull-secret as a `root_cause` instead of leaving it as a bare hop failure.

## Guiding design principle

Two surfaces, two jobs — this is the rule every Option C item follows:

- **Namespace panel = ambient environment picture, always visible.** Node/cluster scheduling headroom, quota, and real LimitRange defaults belong here because they describe the *environment*, not one app. They render whenever the data is readable, regardless of whether anything is currently broken. This is `renderNamespacePlatform` / `renderNamespacePlatformGroup`.
- **App card = surface a platform fact only when it is the cause.** A capacity or pull-secret chip appears on an app card **only** when that fact explains this app's failure — following the existing `filterPlatformForApp(enr, app, diagnosis)` relevance pattern in `app/web/static/index.html` (e.g. `ResourceQuota`/`LimitRange` chips already appear only when `root_cause === "resource_quota_exceeded"` or the event blob matches `exceeded quota`). Option C extends that same gate: capacity chips only on `Pending`/`FailedScheduling`-due-to-resources, pull-secret chips only on `ImagePullBackOff`/`ErrImagePull`.

The result: the namespace panel gets richer for everyone; app cards stay uncluttered and only light up a platform chip when it is actionable.

## Build-for-real-cluster principle (inherited from AE/PD)

Option C reuses the enrichment access model — every new cluster read goes through the existing guarded reads in `context.py` (`ctx.reads[...]`, `guarded_call`) and carries an explicit `AccessState`:

| Situation | Panel / card shows |
|-----------|--------------------|
| Node capacity / secret / limitrange readable | the real value (headroom %, pull-secret status, default request/limit) |
| Read blocked by RBAC (401/403) | **"Access denied (RBAC)"** (nodes are cluster-scoped → common for namespaced users) |
| API unreachable / client method missing | **"unavailable"** |
| Resource type not configured in the namespace | **"None configured"** / **"Not used"** |

No new client API surface is required: `list_nodes`, `list_secrets`, `list_limit_ranges`, and `list_resource_quotas` already exist on `OCPClient` (`app/connection/client.py`) and are already fetched once per namespace by `build_context` (`ctx.reads["_nodes"]`, `ctx.reads["Secret"]`, `ctx.reads["LimitRange"]`, `ctx.reads["ResourceQuota"]`).

## Non-breaking build principle

Option C is additive and rides the existing flags. No new flag is required for the namespace-panel additions (they follow the same `APP_CARD_ENRICHMENT` / `DIAGNOSTIC_PLATFORM_CAUSES` gating that already populates `enrich_ctx`):

| Flag | Default | Effect on Option C |
|------|---------|--------------------|
| `APP_CARD_ENRICHMENT` | `false` | Builds `enrich_ctx`; namespace headroom + LimitRange values + pull-secret detail populate from it |
| `DIAGNOSTIC_PLATFORM_CAUSES` | `false` | Also builds `enrich_ctx` and enables the C3 pull-secret + C1/C2 unschedulable platform causes in the engine |

When both are off, `enrich_ctx` is `None`, `_build_namespace_platform_summary` returns the same summary as today, and `AppFlowReport` is byte-identical to pre-Option-C. Rollback = turn the flags off.

## Phase map (summary)

| Phase | Name | Explains | Gate |
|-------|------|----------|------|
| [C1](phase-c1-node-capacity/) | Node capacity contracts + reads | (foundation for C2) | `NodeCapacity` parsed from `status.capacity`/`status.allocatable`; flag off = unchanged |
| [C2](phase-c2-namespace-headroom/) | Namespace/cluster headroom aggregation + panel UI | Pod `Pending` / `FailedScheduling` / out of room | Headroom on namespace panel; capacity chip on app card only when a pod is unschedulable for resources |
| [C3](phase-c3-pull-secret/) | Pull-secret / private-registry detection + diagnosis cause | `ImagePullBackOff` / `ErrImagePull` | Private-registry pull with missing/invalid pull secret → `image_pull_secret_missing` root cause |
| [C4](phase-c4-limitrange-values/) | LimitRange actual default/request/min/max values | Misconfigured / surprising limits | Namespace panel shows real `default`/`defaultRequest`/`min`/`max` per container |

## What we reuse (do not rewrite)

| Existing asset | Role in Option C |
|----------------|------------------|
| `build_context` / `EnrichmentContext.reads` (`context.py`) | Already fetches nodes, secrets, limitranges, quotas once per namespace — C1–C4 read from `ctx.reads`, add **no** new API calls |
| `_build_namespace_platform_summary` (`app/scanner/app_flows.py`) | The single wiring point where namespace headroom + real LimitRange values attach to `NamespacePlatformSummary` |
| `build_limitrange_group` / `_limitrange_detail` (`namespace_guards.py`) | Extended in C4 to emit real values instead of only types |
| `referenced_names` (`references.py`) + `build_resource_groups` / `_secret_detail` (`resources.py`) | Extended in C3 to distinguish `kubernetes.io/dockerconfigjson` pull secrets |
| `PlatformSnapshot` / `build_platform_snapshot` / `causes_v2` (`app/diagnostic/`) | Extended in C2/C3 for the unschedulable + pull-secret causes |
| `filterPlatformForApp` / `renderNamespacePlatform` / `renderNamespacePlatformGroup` / `renderResourceChips` (`index.html`) | The relevance gate + panel renderers extended in C2–C4 |

## Folder layout

```text
platform-capacity/
  README.md                        ← this file
  BUILD-ORDER.md                   ← dependencies + gates
  phase-c1-node-capacity/
  phase-c2-namespace-headroom/
  phase-c3-pull-secret/
  phase-c4-limitrange-values/
```

## Test

```bash
pytest tests/platform_capacity tests/platform_diagnosis tests/app_card_enrichment -q
```

## Live test (.env)

```env
APP_CARD_ENRICHMENT=true
DASHBOARD_DIAGNOSIS=true
DIAGNOSTIC_PLATFORM_CAUSES=true
```

Rebuild/restart the app, open the dashboard, select a namespace, and confirm: (1) the namespace panel shows scheduling headroom and real LimitRange defaults; (2) an app with a `Pending`/`FailedScheduling` pod shows a capacity chip; (3) an app with `ImagePullBackOff` from a private registry shows a missing pull-secret chip and root cause.
