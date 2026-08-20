# RCA Engine — Architecture (Phase 1)

Phase 1 implements [US-01](user-stories/US-01-detect-and-record-incidents.md) through [US-05](user-stories/US-05-configurable-log-patterns.md). It stays inside the existing OCP-Agent process: **one FastAPI backend**, **one React UI**, no LLM, no mail, no per-app knowledge-base rollup.

Related: [requirements.md](requirements.md) · [user-stories](user-stories/).

---

## 1. What Phase 1 builds

Two planes, one engine:

| Plane | Job | Cost |
|---|---|---|
| **Detect** | Watch Kubernetes API; classify; **record incidents** | Cheap, continuous, no ELK |
| **Explain** | On **RCA click** (or standalone form): query ELK, match catalog, return a report | Bounded, on demand |

Live hop diagnosis on the dashboard is unchanged. RCA is an add-on: incidents can remain after hops are green.

```text
API = trigger + kube-why
ELK = app-why (only when asked)
Dashboard = hops + incident list + RCA button + evidence panel
Standalone /rca = same engine, user supplies index + time
```

**Agreed build shape:** a **deterministic ReAct-style loop** (no LLM in Phase 1). Tools and budgets are first-class so an LLM can later choose the next step or write a summary from the same report JSON. The UI must show **evidence**: the log lines the engine used to name the RCA.

---

## 2. Logical architecture

```mermaid
flowchart TB
  subgraph users [SRE]
    DASH["Dashboard UI<br/>hops + RCA + evidence logs"]
    STAND["Standalone /rca<br/>index + from/to + optional filters"]
  end

  subgraph ocpagent ["OCP-Agent process (Phase 1)"]
    subgraph api [FastAPI]
      INC["Incident API<br/>list / get by app"]
      RUN["RCA run API<br/>incident_id OR ad-hoc window"]
    end

    subgraph detect [Detect plane — always on]
      SCH["Existing namespace scheduler / Watch"]
      DET["Incident detector<br/>pods + events in WATCH_NAMESPACES"]
      CLS["Classifier<br/>rollout/manual/scale vs kube-driven"]
    end

    subgraph explain [Explain plane — ReAct loop, on demand]
      LOOP["Investigate loop<br/>observe → act → observe<br/>rules pick next act; budget stops"]
      WIN["Window builder"]
      ELK["ELK adapter<br/>httpx _search, caps"]
      PAT["Pattern matcher"]
      RPT["Report + evidence pack<br/>matches, cited log lines, Kibana"]
    end

    STORE[("Incident store SQLite")]
    CAT[("Pattern catalog file")]
  end

  subgraph external [External systems]
    KUBE["OpenShift API server<br/>Pod status, Events, ReplicaSets"]
    ES["Elasticsearch / OpenSearch"]
    KIB["Kibana<br/>deep-link only"]
  end

  DASH --> INC
  DASH --> RUN
  STAND --> RUN

  SCH --> DET
  DET --> KUBE
  DET --> CLS
  CLS --> STORE
  INC --> STORE

  RUN --> STORE
  RUN --> LOOP
  LOOP --> WIN
  LOOP --> ELK
  ELK --> ES
  LOOP --> PAT
  PAT --> CAT
  LOOP --> RPT
  RPT --> KIB
  RPT --> DASH
  RPT --> STAND
```

**Read the diagram left-to-right:** the UI never talks to ELK or the API server directly. Detect writes incidents. Explain runs a **bounded investigate loop**, then returns a report whose **evidence** (cited log lines) is rendered on screen.

---

## 3. Control vs data flow

### 3.1 Detect loop (no logs)

```mermaid
sequenceDiagram
  participant Sch as Scheduler / Watch
  participant Det as Detector
  participant Kube as Kube API
  participant Cls as Classifier
  participant DB as Incident store

  loop every 20s-60s or Watch events
    Sch->>Det: tick watched namespaces
    Det->>Kube: list/watch pods + events
    Kube-->>Det: status, UIDs, restartCount, Events
    Det->>Cls: candidate change
    alt expected rollout / scale / manual delete
      Cls-->>DB: optional low-priority or skip
    else kube-driven or unknown
      Cls->>DB: upsert incident T, reason, old/new pod
    end
  end
```

Kubelet wrote the termination reason; ReplicaSet created the new pod; **this process only snapshots** that. If the API has no reason, store `unknown`.

### 3.2 Investigate loop (ReAct-shaped, no LLM)

Phase 1 uses the **same loop an agent would**, with **rules** as the policy. It does **not** stream the whole index until something appears. Each act is a bounded tool; stop on match, unknown, or budget.

```text
TRIGGER: incident at T (or standalone from/to)
  step: build_window
  step: search_elk          ← Search 1: identity + time + error-biased query, capped
  step: cluster_templates   ← optional Drain3 / ES aggs on the fetched set only
  step: match_patterns      ← catalog on lines + templates
  step: search_elk          ← Search 2 only if Search 1 returned zero hits (widen)
STOP: budget  OR  two searches  OR  timeout
  → report { kube_failure, log_findings[], evidence[], conclusion status }
```

There is **no demo report and no fabricated OOM**. Until ELK is configured, `/api/rca/run` returns **501**.

Later: LLM may **choose the next allowlisted tool** or **narrate** the JSON. It must not invent the window, kube reason, or uncited log lines.

```mermaid
sequenceDiagram
  participant UI as Dashboard or /rca
  participant API as RCA run API
  participant Loop as Investigate loop
  participant DB as Incident store
  participant ELK as ELK adapter
  participant ES as Elasticsearch
  participant Pat as Pattern matcher

  UI->>API: POST /api/rca/run
  alt from dashboard
    API->>DB: load incident T, pod, kube reason
  else standalone
    API->>API: user index + from/to
  end
  API->>Loop: start run (budget)
  loop until stop
    Loop->>ELK: search_elk (window, caps)
    ELK->>ES: _search
    ES-->>ELK: hits
    Loop->>Pat: match_patterns
    Pat-->>Loop: matches + cited lines
  end
  Loop-->>API: report + evidence pack + steps taken
  API-->>UI: RCA JSON
  UI->>UI: verdict + Evidence panel (cited logs)
```

### 3.3 Evidence (required on screen)

The UI must show **which logs justified the RCA**, not only a title.

Each cited line includes: timestamp, pod (if known), matched rule id, raw message, highlight of the match. Unmatched ERROR/FATAL stay in a separate **Other errors** bucket so unknown issues are still visible.

If ELK is empty or down: kube facts still show; evidence panel states why there are no log lines. No fabricated samples.

### 3.4 How ELK is searched (45 minutes vs 2 hours)

The engine **never downloads the whole window**. Duration only sets the **query filter**. Elasticsearch does the filtering; we pull a **budgeted sample** and analyze that.

**Default (dashboard, incident at T):** `T−5m` … `T+1m`. A 2-hour user window on `/rca` is still one (or two) bounded searches, not a 2-hour tail.

**What we search for (Query DSL, profile fields):**

1. Time: `@timestamp` (or profile timestamp) in `[from, to]`.
2. Identity: namespace + pod (old pod first) + optional app label — from the incident, not guessed.
3. Bias (not exclusive): `ERROR`/`FATAL`/`WARN`, or tokens from kube reason (`OOMKilled`, `OutOfMemory`, `Killed`).
4. Caps: `size` ≤ 300, timeout, max bytes. Sort: around `T` if known, else newest first.
5. **Search 2** only if hit_count is 0: same identity, slightly wider time or drop the error bias. Never a third full dump.

If the user asked for 45 minutes or 2 hours and ES says 80k hits, we still take **300** (or an aggregation). The rest stay in Kibana via the deep-link.

```text
45 min or 2 h window
    → ES filter (time + ns + pod)
    → count / sample (max 300) + optional terms agg
    → normalize records
    → template cluster (Drain3 or ES aggs)     ← reduce 300 lines → ~N templates
    → catalog regex on templates + error lines
    → cite 1–3 exemplar lines per finding
```

**Drain3** (IBM log template miner) is useful **after** the fetch, not instead of ELK:

| | Catalog regex | Drain3 |
|---|---|---|
| Job | Known issues we already named (`OutOfMemoryError`) | Collapse similar lines (`timeout after <*> ms`) |
| 2-hour noise | Misses unknown wording | Shows “what kinds of messages dominated” |
| Input | Fetched records | Same capped set (hundreds, not millions) |

Phase 1: ES query + catalog + cited lines. Drain3 (or ES `significant_terms` / message prefix agg) is the **analyzer on the sample** when the window is large or catalog misses. It does not query Elasticsearch by itself and does not prove root cause — templates are findings, kube reason stays primary.

---

## 4. Placement in the existing product

Phase 1 does **not** add a new deployable.

| Existing | Role for RCA |
|---|---|
| `app/web/server.py` | Mount RCA routes |
| `app/runtime/scheduler.py` | Hook detector on the same NS refresh (or a dedicated Watch) |
| `app/connection` | Pods, events, ReplicaSets — same client as hops |
| `frontend/` | Enterprise slate UI: incident + **RCA** + evidence panel; route `/rca` |
| `httpx` | Elasticsearch `_search` (OpenSearch-compatible) |
| Local SQLite | New `data/rca_incidents.db` (or table beside session DB) |

Suggested package layout (implementation later):

```text
app/rca/
  detector.py      # US-01
  classify.py      # US-02
  store.py         # incidents
  elk_client.py    # bounded search
  patterns.py      # US-05
  report.py        # assemble JSON
  api.py           # list incidents + run RCA

RCA-engine/catalog/patterns.yaml
frontend/src/pages/RcaPage.tsx              # standalone index + time
frontend/src/components/RcaPanel.tsx        # verdict + Evidence (cited logs)
frontend/src/components/InvestigationDrawer.tsx  # RCA button on app detail
```

Docs stay under `RCA-engine/`; runtime code lives in `app/rca/` so it shares config, RBAC, and the dashboard process.

---

## 5. Component responsibilities

| Component | Does | Does not |
|---|---|---|
| **Detector** | Diff pod UID, restartCount, lastState, Events | Read ELK or app HTTP |
| **Classifier** | rollout vs OOM/crash/probe/evict/deleted/unknown | Guess SQL/GC |
| **Incident store** | Durable list per app; dedupe cooldown | Knowledge-base aggregates (US-06) |
| **Investigate loop** | Ordered tools, observations, stop policy | Unbounded log scan; LLM required |
| **ELK adapter** | 1–N capped `_search` inside budget | Background log tail |
| **Pattern matcher** | Regex catalog; attach **cited lines** to each match | Train or LLM-classify |
| **Report assembler** | Kube facts + matches + evidence[] + other ERROR/FATAL + Kibana + steps[] | Prose narrative (LLM later) |
| **Dashboard UI** | Incident, RCA button, **Evidence** panel | Talk to ES |
| **Standalone UI** | Index + time form; same Evidence panel | Require a live incident |

---

## 6. Data

### Incident (detect plane)

```text
id, namespace, app, workload_kind, workload_name
old_pod_name, old_pod_uid
new_pod_name, new_pod_uid
occurred_at (T)
kube_reason          # oom_killed | crash | probe_kill | evicted | rollout | deleted | unknown
rca_worthy           # false if ignored
dedupe_key           # app + reason bucket
created_at
```

### RCA report (explain plane, not persisted in Phase 1 unless cheap)

```text
incident_id? | ad_hoc: { index, from, to, filters }
kube_facts
window
steps[]              # loop trace: tool, observation summary (LLM-ready)
elk: { index, hit_count, error? }
matches[]:
  id, title, severity, count, first_ts, last_ts
  evidence[]: { ts, pod, message, matched_span, source }
other_errors[]       # capped unmatched ERROR/FATAL (not cited as RCA)
kibana_url
verdict              # catalog title or unknown
```

**Evidence rule:** a match is only shown as RCA if it has at least one `evidence` line from the ELK window. The screen cites those lines.

Persisting full RCA JSON is optional in Phase 1; **incidents must persist**. Re-clicking RCA may re-query ELK.

---

## 7. Trust and safety boundaries

```text
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│ SRE browser  │ --> │ FastAPI      │ --> │ Kube API     │  detect
│              │     │              │ --> │ Elasticsearch│  explain only
└──────────────┘     └──────────────┘     └──────────────┘
```

- Browser never holds ELK passwords; server-side config (`ELK_URL`, index default, credentials).
- Standalone UI may **override index and time**; still executed by the server with the same caps.
- Watch stays inside `WATCH_NAMESPACES`.
- ELK: max hits, max bytes, timeout, no fan-out across all pods.
- Pattern catalog is trusted operator config (not user-supplied regex from the browser in Phase 1).

---

## 8. Config (Phase 1)

```text
# Detect
RCA_DETECT_ENABLED=true
RCA_POLL_SEC=30                 # if not using Watch
RCA_DEDUPE_SEC=600

# Explain
ELK_URL=
ELK_INDEX_DEFAULT=app-logs-*
ELK_USERNAME= / API key
ELK_VERIFY_SSL=
RCA_WINDOW_BEFORE_SEC=300
RCA_WINDOW_AFTER_SEC=60
RCA_MAX_HITS=300
RCA_MAX_BYTES=262144
RCA_ELK_TIMEOUT_SEC=10
RCA_PATTERNS_PATH=RCA-engine/catalog/patterns.yaml
```

---

## 9. Explicitly later (not this architecture)

| Later | Why it waits |
|---|---|
| US-06 knowledge base | Needs incident history **plus** RCA pattern hits rolled up per app |
| US-07 email | Needs a stable incident URL to land on |
| LLM summary | Writes prose from the report JSON; must not pick the window or invent cause |
| Separate RCA microservice | Unneeded until this process is proven |

Those plug in **on the same incident, loop, and report objects**; they do not change the two-plane design. The LLM must only cite `evidence[]` already on the report.

---

## 10. Enterprise UI (React)

Same app as the dashboard: Vite + React, existing slate tokens (`--bg`, `--panel`, `--accent`, `--fail`, `--warn`, `--ok`, IBM Plex). Table-first, no card farm.

| Surface | Layout |
|---|---|
| **Dashboard → Investigate** | Existing drawer: hops + incident strip + **Run RCA**. After run: verdict chip, then **Evidence** (mono log lines, match highlight, rule tag). Kibana link. Loop steps collapsed (for debug / future LLM). |
| **`/rca`** | Full page: left — index, from/to, optional ns/app/pod, Run. Right — same `RcaPanel` (verdict + evidence). |

Rules:

1. Evidence is first-class, not a tooltip. If the engine named `java_oom`, the user sees the `OutOfMemoryError` lines.
2. Severity color on chips only; logs stay readable mono on `--panel-2`.
3. Empty/error ELK is an honest state, not a spinner forever.
4. Timing: show RCA run ms in the strip when a run completes.
5. Shared `RcaPanel` for drawer and standalone so the report never forks.

---

## 11. Phase 1 success (architecture view)

1. Detector + store run without ELK configured (incidents still appear).
2. RCA button and `/rca` share one run path (**investigate loop**).
3. Classifier prevents rollouts from looking like failure RCAs.
4. Catalog file changes change matches on the next run.
5. Watch/poll never searches Elasticsearch.
6. UI shows **cited log evidence** for each RCA match (or a clear empty/error state).
7. Report JSON includes `steps[]` + `evidence[]` so an LLM can be added later without a new pipeline.
