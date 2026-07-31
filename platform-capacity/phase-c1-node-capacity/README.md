# Phase C1 — Node capacity contracts + reads

> **Status:** PLANNED
> **Depends on:** AE enrichment context (`app/scanner/enrichment/context.py` already fetches `ctx.reads["_nodes"]`)
> **Unlocks:** C2 (namespace/cluster headroom aggregation)
> **Flag:** `APP_CARD_ENRICHMENT` / `DIAGNOSTIC_PLATFORM_CAUSES` (either builds `enrich_ctx`; default `false`)

## Goal

Read node **`status.capacity`** and **`status.allocatable`** (CPU + memory) and expose them as typed, parsed values — the foundation the C2 headroom aggregation needs. Today this is a **GAP**:

- `build_node_conditions()` in `app/scanner/enrichment/namespace_guards.py` reads only `Ready` + pressure conditions (`_PRESSURE = {"MemoryPressure", "DiskPressure", "PIDPressure", "NetworkUnavailable"}`) and never touches `status.capacity` / `status.allocatable`.
- `_hop_nodes()` in `app/scanner/app_flows.py` prints node names only (`", ".join(nodes)`).

C1 adds the parse + contract; it does **not** yet aggregate or render (that is C2).

## Current-state anchors

| Symbol | File | Today |
|--------|------|-------|
| `build_node_conditions()` | `app/scanner/enrichment/namespace_guards.py` | Ready/pressure only |
| `_hop_nodes()` | `app/scanner/app_flows.py` | node names only |
| `ctx.reads["_nodes"]` | `app/scanner/enrichment/context.py` | already `guarded_call(list_nodes)` — **reuse, no new read** |
| `OCPClient.list_nodes()` | `app/connection/client.py` | already exists (cluster-scoped, no namespace arg) |
| `NodeCondition` | `app/schemas/app_resources.py` | `name`, `ready`, `issues[]` |

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| C1.1 | Schema | `app/schemas/app_resources.py` | Add `NodeCapacity(name, cpu_capacity, cpu_allocatable, mem_capacity, mem_allocatable, cpu_allocatable_cores, mem_allocatable_bytes)`; optionally add matching optional fields to `NodeCondition` so a card can show one node's headroom |
| C1.2 | Builder | `app/scanner/enrichment/namespace_guards.py` | Pure `build_node_capacity(read) -> tuple[list[NodeCapacity], AccessState]` mirroring `build_node_conditions`; parse `status.capacity`/`status.allocatable` (`cpu`, `memory`) |
| C1.3 | Quantity parsing | reuse the AE3 CPU/mem quantity helper (from `list_pod_metrics` parsing) | Parse `"500m"`→cores, `"2"`→cores, `"4Gi"`/`"8000000Ki"`→bytes into numeric fields for aggregation |
| C1.4 | Wiring (read-only) | `app/scanner/app_flows.py` | Nothing new to fetch — `_build_namespace_platform_summary` already receives `enrich_ctx`; C2 consumes `ctx.reads["_nodes"]`. Optional: enrich `_hop_nodes` detail with the hosting node's allocatable |

## Schema additions (proposed)

```python
class NodeCapacity(BaseModel):
    name: str
    cpu_capacity: str | None = None        # raw, e.g. "8"
    cpu_allocatable: str | None = None     # raw, e.g. "7500m"
    mem_capacity: str | None = None        # raw, e.g. "32Gi"
    mem_allocatable: str | None = None     # raw, e.g. "30000Mi"
    cpu_allocatable_cores: float | None = None   # parsed, for aggregation
    mem_allocatable_bytes: int | None = None     # parsed, for aggregation
```

`NodeCapacity` is additive; nothing consumes it until C2, so C1 can land on its own.

## Access states

- Nodes are **cluster-scoped**: a namespaced user typically cannot read them → `rbac_denied` (empty list). `build_node_capacity` returns `([], state)` exactly like `build_node_conditions`.
- Missing client method / unreachable API → `unavailable`.

## Out of scope

- Aggregation of headroom across nodes/namespace (C2).
- Any UI (C2).
- Taints / affinity / nodeSelector reasoning (future C5).

## Test plan

`tests/platform_capacity/c1/`:

1. `build_node_capacity` parses `status.capacity`/`status.allocatable` for a node with `cpu: "8"`, `memory: "32Gi"`.
2. Quantity parser: `"500m"`→`0.5` cores; `"2"`→`2.0`; `"4Gi"`→`4294967296` bytes; `"8000000Ki"`→bytes.
3. RBAC-denied node read → `([], "rbac_denied")`.
4. Missing `_nodes` read → `([], "unavailable")`.
5. Flag off → `AppFlowReport` byte-identical (no `enrich_ctx`).

## Acceptance criteria

- `pytest tests/platform_capacity/c1` green.
- `NodeCapacity` round-trips; parsed numeric fields correct for `m`/`Ki`/`Mi`/`Gi`/plain units.
- No new `OCPClient` method and no new per-scan API call (reuses `ctx.reads["_nodes"]`).
- Flags off → report unchanged.
