# Phase C2 — Namespace/cluster headroom aggregation + panel UI

> **Status:** PLANNED
> **Depends on:** C1 (`NodeCapacity` + parsed allocatable)
> **Unlocks:** the highest-value Option C outcome — the namespace panel can finally answer "is this environment full?"
> **Flag:** `APP_CARD_ENRICHMENT` (panel data) · `DIAGNOSTIC_PLATFORM_CAUSES` (optional engine cause)

## Goal

Aggregate **scheduling headroom** — sum of pod resource **requests** vs node **allocatable** — at the cluster and per-namespace level, surface it in the namespace platform panel (ambient, always visible), and surface a capacity chip on an app card **only** when a pod is `Pending` / `FailedScheduling` due to insufficient resources.

This is the highest-value item in Option C: pod `Pending` / `FailedScheduling` / "namespace out of room" is a top failure, and the namespace panel currently cannot answer it.

## Current-state anchors

| Symbol | File | Today |
|--------|------|-------|
| `_build_namespace_platform_summary()` | `app/scanner/app_flows.py` | builds `NamespacePlatformSummary` with `pod_count`, `network_policy_count`, `resource_quotas`, `limit_ranges` — no capacity |
| `NamespacePlatformSummary` | `app/schemas/apps.py` | no capacity/headroom field |
| `AppFlowsReport` | `app/schemas/apps.py` | `namespace_platform: list[NamespacePlatformSummary]` — no cluster capacity |
| `renderNamespacePlatform()` / `renderNamespacePlatformGroup()` | `app/web/static/index.html` | renders quota + limit_ranges groups; meta line shows pod count + NP count |
| `filterPlatformForApp()` | `app/web/static/index.html` | relevance gate — quota/limit chips only when `resource_quota_exceeded` |

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| C2.1 | Schema | `app/schemas/apps.py` | Add `NamespaceCapacity(allocatable_cpu_cores, allocatable_mem_bytes, requested_cpu_cores, requested_mem_bytes, cpu_headroom_pct, mem_headroom_pct, node_count, unschedulable_pods)`; add `capacity: NamespaceCapacity \| None = None` to `NamespacePlatformSummary`; optional `cluster_capacity: NamespaceCapacity \| None = None` on `AppFlowsReport` |
| C2.2 | Aggregation | `app/scanner/app_flows.py` `_build_namespace_platform_summary` | Sum container `resources.requests.cpu`/`memory` across pods (reuse C1 quantity parser); allocatable = sum of `NodeCapacity` from `ctx.reads["_nodes"]`; headroom = `(allocatable - requested) / allocatable`; count pods in `Pending` with `FailedScheduling`/`Insufficient cpu/memory` |
| C2.3 | Panel UI | `app/web/static/index.html` `renderNamespacePlatform` | Add a "Scheduling headroom (requests vs allocatable)" group via a new `renderNamespaceCapacity(summary.capacity)`; reuse the existing warn-bar CSS pattern for a CPU/mem headroom bar |
| C2.4 | App-card relevance | `app/web/static/index.html` `filterPlatformForApp` | Add a capacity branch: surface a capacity chip only when `diagnosis.root_cause === "pod_unschedulable"` **or** the event blob matches `/failedscheduling\|insufficient (cpu\|memory)\|didn.t match.*resources/` |
| C2.5 | Engine (optional) | `app/diagnostic/platform_snapshot.py`, `types.py`, `causes_v2.py` | Feed headroom exhaustion into a capacity signal; strengthen the existing `pod_unschedulable` cause when namespace headroom is ~0 and a pod is `Pending` |

## Schema additions (proposed)

```python
class NamespaceCapacity(BaseModel):
    node_count: int = 0
    allocatable_cpu_cores: float | None = None
    allocatable_mem_bytes: int | None = None
    requested_cpu_cores: float | None = None
    requested_mem_bytes: int | None = None
    cpu_headroom_pct: float | None = None   # 100 * (alloc - requested) / alloc
    mem_headroom_pct: float | None = None
    unschedulable_pods: int = 0             # Pending pods with FailedScheduling
    state: AccessState = "ok"               # rbac_denied when nodes unreadable
```

## UI additions

- **Namespace panel (always visible when readable):** a new "Scheduling headroom (requests vs allocatable)" section rendered by `renderNamespacePlatform`, after the meta line and before the quota group. Shows `CPU ▓▓▓▓▓░░ 62% free · Mem ▓▓▓░░░░ 31% free · N nodes` and, when `unschedulable_pods > 0`, a warning "M pod(s) Pending — namespace may be out of room". When `capacity.state === "rbac_denied"`, show "Node capacity: Access denied (RBAC)".
- **App card (relevance-gated):** capacity chip only appears through `filterPlatformForApp` when the app's failure is a resources-based scheduling failure — matching the existing pattern where `ResourceQuota`/`LimitRange` chips appear only when quota is the cause.

## Design principle in effect

- **Namespace panel = ambient:** headroom renders whenever nodes are readable, even when every app is healthy — it describes the environment.
- **App card = only when the cause:** a capacity chip is suppressed for healthy apps and for failures unrelated to scheduling, exactly like `filterPlatformForApp` already suppresses quota chips unless quota is the root cause.

## Out of scope

- Live usage headroom (that is AE3 metrics; C2 is **requests vs allocatable**, i.e. scheduling capacity, and the panel label must say so).
- Taints / affinity / nodeSelector as the unschedulable reason (future C5).

## Test plan

`tests/platform_capacity/c2/`:

1. Aggregation: 3 nodes (allocatable 8 cores each) + pods requesting 20 cores total → `cpu_headroom_pct ≈ 16.7`.
2. Memory aggregation across `Gi`/`Mi` mixed units.
3. `unschedulable_pods` counts a `Pending` pod with a `FailedScheduling` / `Insufficient cpu` event.
4. Nodes `rbac_denied` → `capacity.state == "rbac_denied"`, headroom `None`, panel shows RBAC note.
5. UI: `filterPlatformForApp` returns a capacity group only when root cause is `pod_unschedulable` or the event blob matches; healthy app → no capacity chip.
6. Flags off → `NamespacePlatformSummary` has `capacity = None`; report unchanged.

## Acceptance criteria

- `pytest tests/platform_capacity/c2` green.
- Namespace panel shows scheduling headroom (CPU + mem) and node count; degrades to an RBAC note when nodes are unreadable.
- App card shows a capacity chip **only** when a pod is `Pending`/`FailedScheduling` for resources.
- Headroom is labeled as requests-vs-allocatable (not confused with live usage).
- Flags off → byte-identical report.
