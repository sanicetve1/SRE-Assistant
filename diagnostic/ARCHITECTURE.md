# Diagnostic Engine — Architecture

> Extensible by design: new hops, causes, and probes register without rewriting the graph.

## 1. Goals

1. **Deterministic root cause** for app-scoped OCP issues before the LLM narrates.
2. **Skip** hops already known healthy; **rerun** one discriminating probe when ambiguous.
3. **Never break** the working agent: feature modes `off | shadow | gather | full`.
4. **Grow** via catalogs and probe adapters — not one-off if/else for each demo app.

## 2. Control vs data plane

```mermaid
flowchart TB
  subgraph sensors [Data plane — already mostly built]
    MCP[OCP MCP tools]
    Scan[AppFlowScanner + change_context]
  end

  subgraph engine [Control plane — this track]
    Snap[InvestigationSnapshot]
    Walk[HopWalker]
    Score[CauseScorer]
    Cat[CauseCatalog]
    Diag[Diagnosis]
    Probe[ProbePlanner]
  end

  subgraph present [Presentation — existing nodes]
    Think[agent_think]
    Fmt[format_answer]
    Sug[suggested_actions]
  end

  MCP --> Snap
  Scan --> Snap
  Snap --> Walk --> Score
  Cat --> Score
  Score --> Diag
  Diag --> Probe
  Probe -->|next_probe pending_tool_calls| Think
  Diag -->|shadow or full| Fmt
  Diag -->|full| Sug
  Think -->|evidence| Snap
```

| Layer | Owns | Does not own |
|-------|------|--------------|
| **Sensors** | Cluster truth (objects, events, hops) | Cause ranking |
| **Engine** | Hop order, cause scores, next probe, stop | Prose, UX chrome |
| **LLM** | Finding/Evidence wording from Diagnosis | Inventing a different root cause in `full` mode |
| **Suggestions** | Copy cards from `operator_actions` | Ranking failed tools over remediations |

## 3. Core types (contracts — D01)

### 3.1 HopId (ordered chain)

Fixed order for **app reachability** (v1). Future hops append; never reorder without a version bump.

```text
route → traffic → service → endpoints → workload → pods → container → nodes
```

| HopId | Observation | Typical fail signals |
|-------|-------------|----------------------|
| `route` | Route exists, targets Service | Missing route, wrong service name |
| `traffic` | Optional HTTP probe | 5xx / timeout (Phase 14) |
| `service` | Service + selector | Missing service |
| `endpoints` | Ready backends | 0 ready |
| `workload` | Deploy/STS/DC desired & ready | desired=0, progress deadline |
| `pods` | Pods for selector | 0 pods, Pending, CrashLoop, … |
| `container` | Config/image/probes/logs | CreateContainerConfigError, probe fail |
| `nodes` | Optional pressure / NotReady | Only if pods pinned to bad node |

### 3.2 InvestigationSnapshot

Normalized input to the engine (built from dashboard report and/or MCP evidence):

- `namespace`, `app` (required for app-scoped diagnose)
- `hops[]` — status/detail per HopId (unknown allowed)
- `workload` — kind, desired, ready, name
- `pods[]` — name, phase, ready, symptoms
- `events[]` — **scoped to app** (D07 hard filter)
- `resources` — optional Service/Route/STS snippets
- `evidence_refs[]` — tool call ids for citation

### 3.3 CauseId + CauseCatalog entry

Each cause is a **plugin record**:

| Field | Purpose |
|-------|---------|
| `id` | Stable string (`scaled_to_zero`, `config_key_missing`, …) |
| `hop` | Primary hop where it applies |
| `match` | Pure function / rules on Snapshot → score −1..1 or kill |
| `next_probe` | Optional `(tool, args_builder)` if score ambiguous |
| `operator_actions` | Templates → concrete `oc` with kind/name/ns |
| `severity` | info / medium / high |
| `version` | Catalog schema version |

**Extensibility:** add a catalog entry + tests; no graph change.

### 3.4 Diagnosis (engine output)

```text
schema_version: 1
app, namespace
failing_hop: HopId | null
root_cause: CauseId | null
confidence: 0.0–1.0
summary: one-line machine summary (LLM may paraphrase)
evidence: [{ref, fact}]
ruled_out: [CauseId]
open_hypotheses: [CauseId]     # if confidence low
next_probe: {tool, args} | null
operator_actions: [{action, command, risk, reason}]
status: complete | needs_probe | inconclusive | skipped
```

## 4. Algorithms

### 4.1 Hop walk (linear with skip)

1. Load hop statuses from Snapshot (dashboard seed or prior probes).
2. Find **first** hop with `fail|warn|unknown` that is required.
3. **Skip** hops with `ok` (and optional hops like `traffic` if disabled).
4. Score causes for that hop only.
5. If one cause wins (`confidence ≥ threshold`) → `complete`.
6. If ambiguous → set `next_probe`, status `needs_probe`.
7. After probe evidence merges into Snapshot → **re-enter from same hop** (or walk back one hop if evidence proves earlier break).

### 4.2 Walk-back

If Endpoints fail but pods_list shows 0 pods and workload desired=0, failing hop may stay `endpoints` while root_cause is `scaled_to_zero` on `workload` — record `failing_hop` = first user-visible break, `root_cause.hop` = causal hop. Both fields are first-class.

### 4.3 Confidence thresholds (tunable)

| confidence | Engine status | `full` mode behavior |
|------------|---------------|----------------------|
| ≥ 0.85 | `complete` | Bind LLM packet + suggestions |
| 0.5–0.85 | `needs_probe` or weak complete | Prefer probe; else fallback playbooks |
| < 0.5 | `inconclusive` | Fallback to today’s LLM + playbooks |

## 5. Graph integration (non-breaking)

```mermaid
sequenceDiagram
  participant R as resolve/select
  participant T as agent_think
  participant E as diagnostic engine
  participant G as run_tools
  participant F as format_answer

  R->>T: question + tools
  alt mode off
    T->>G: LLM tool calls
    G->>T: evidence
    T->>F: LLM answer
  else mode shadow or gather or full
    T->>E: Snapshot from evidence + seed
    E-->>T: Diagnosis
    alt status needs_probe and mode gather|full
      T->>G: next_probe only or union LLM tools
      G->>T: evidence
    else status complete or mode shadow
      T->>F: answer (+ Diagnosis on state)
    end
  end
```

**Compatibility rules**

- `off`: zero behavior change.
- `shadow`: `state["diagnosis"]` set; format_answer ignores it for text/suggestions.
- `gather`: replace/augment `maybe_force_tool_gathering` with ProbePlanner; LLM answer path unchanged until D05.
- `full`: format_answer injects Diagnosis packet into prompt; `build_suggested_actions` prefers `operator_actions`.

Math profile and clarification path: engine **skipped** (`status: skipped`).

## 6. Package layout (when implemented)

```text
app/diagnostic/
  __init__.py
  types.py           # HopId, Diagnosis, Snapshot, …
  catalog/
    __init__.py      # registry
    causes_v1.py     # initial CauseId entries
  walker.py          # hop order + skip
  scorer.py          # score causes for hop
  planner.py         # next_probe
  snapshot.py        # build Snapshot from evidence / AppFlowReport
  scope.py           # app label / owner filter (D07)
  modes.py           # feature flag helpers
```

Probes stay as thin adapters calling existing MCP tool names — no duplicate K8s client required in v1 (dashboard seed may use scanner objects already fetched).

## 7. Future enhancement hooks (do not build in D01–D05)

| Hook | Extension point |
|------|-----------------|
| New hop | Append to `HOP_ORDER` + snapshot builder + optional causes |
| New cause | Catalog entry + fixture test |
| Metrics / Prometheus | New probe adapter; cause `resource_pressure` |
| Node debug MCP | Probe when hop=`nodes` |
| RAG runbooks | Post-process `operator_actions` text by CauseId |
| Multi-app / cluster | Separate Snapshot builder; same scorer |
| Remediation verify | Re-run diagnose after write (D08+) |

## 8. Explicit non-goals (v1)

- Replacing MCP with a new server
- Auto-executing fixes
- Full cluster health (Operators, etcd) — different product surface; may share Snapshot later
- Perfect LLM-free answers for novel unknown failures — `inconclusive` → fallback is correct
