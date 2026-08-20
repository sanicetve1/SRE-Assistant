# RCA Engine — Requirements

## Goal

Keep the existing OpenShift SRE **dashboard** for live hop diagnosis, and add an **RCA (root cause analysis) capability** that:

1. Detects **pod restart / replace / eviction** from the **Kubernetes API only** (not by polling application logs).
2. Records an **incident** even after the app looks healthy again (kube self-healed).
3. Lets an SRE open **RCA on demand**: fetch a **time-bounded ELK window** and **pattern-match known errors** in logs.
4. Later (not v1): email the SRE with the kube reason, pod/app, and links to the dashboard RCA + Kibana.

The RCA engine must also be usable as a **standalone UI**: the user enters an ELK **index** and **time range** (and optional pod/app/namespace) and gets the same report without a live cluster incident.

**v1 does not use an LLM or an agent.** Explain is a **deterministic ReAct-style loop** (tools + budget). An LLM may later choose the next tool or write a summary from the same report. Mail is a later phase. The UI must show **cited log evidence** for each match.

**Incident record vs knowledge base:** v1 **stores incidents** per app (so a green dashboard does not erase the event). That is **not** yet a per-app **knowledge base** of recurring known issues (frequency, last seen, “this app often OOMs with sql_timeout”). That is a follow-on user story.

User stories: [`user-stories/`](user-stories/). Architecture (Phase 1): [`architecture.md`](architecture.md).

---

## Problem this solves

Kubernetes routinely **restarts a container** or **replaces a pod** when something fails (OOM, crash, failed liveness, eviction). After that, Route/Service/Pods look healthy. A refresh-only dashboard often shows **green** even though:

- The failure will likely **recur** (e.g. a slow DB query that blows the heap days later).
- `oc logs` on the **new** pod does not contain the failure.
- The **new** pod does not carry “I replaced UID X because OOM.”
- Application root cause (slow SQL, leak, GC) is **never** a native API field.

So: **API = trigger and kube-why. ELK = app-why. Dashboard = live hops + incident + RCA view.**

---

## Non-goals (v1)

- Continuously tailing or polling every pod’s application logs.
- HTTP route probes on the watch loop (those can load the apps).
- Predicting “this pod will crash in N minutes.”
- Auto-fixing code or DB queries.
- LLM narrative or agentic log search.
- Email / Slack (phase 2).
- A separate deployable microservice (same FastAPI + React app).
- A per-app **knowledge base** that learns recurring issues over time (see US-06). v1 only keeps an incident list.

---

## Actors and entry points

| Entry | Who | Input | Output |
|---|---|---|---|
| Dashboard | SRE looking at an app | Incident already recorded from API watch | Incident row + **RCA** button |
| Standalone `/rca` | SRE with a known window | Index, from/to, optional filters | Same RCA report |
| Phase 2 mail | SRE inbox | Auto on new kube-driven incident | Reason, pod, app, dashboard link, Kibana link |

---

## Functional requirements

### 1. Keep the dashboard

Live hop diagnosis stays as it is (Route → Service → Endpoints → Pods, ingress, OOM while evidence is still on the pod, etc.). RCA is an **add-on**, not a replacement.

### 2. Cluster trigger (API only)

On a modest interval (about **20s–60s**) or Watch, list **pods + events** in `WATCH_NAMESPACES` only.

Detect:

- Container **restart** (`restartCount` up, `lastState.terminated`).
- Pod **UID/name replaced** for the same workload (old pod gone, new pod created).
- **Eviction**, Failed phase, `OOMKilled` / exit 137, liveness **Unhealthy** then Killing.

**Do not** query ELK on this loop.

The **API server does not decide** to replace pods. It stores objects. **Kubelet** writes termination/OOM/probe status; the **ReplicaSet controller** creates a new pod when desired replicas are missing. The product must snapshot **whatever kube still exposes** at detection time. If there is no reason, store `unknown` — do not invent one.

### 3. Classify: ignore vs incident

| Ignore or low priority (expected) | Incident (RCA-worthy) |
|---|---|
| Deployment / GitOps **rollout** (new ReplicaSet / spec change) | Kubelet **OOM**, crash, liveness kill |
| Manual `oc delete pod` / user restart (when identifiable) | **Eviction** (node pressure) |
| Scale / HPA replica count change | Restart spike with **no** matching deploy |
| Explicit `rollout restart` | UID replace with kube failure evidence |

If classification is unclear, record the incident as `unknown` with timestamp `T`.

### 4. Incident record (durable)

When a kube-driven event is detected, persist at least:

- App, namespace, workload kind/name
- Old pod name/UID (if known), new pod name/UID
- Time `T`
- Kube reason: `oom_killed` | `crash` | `probe_kill` | `evicted` | `rollout` | `deleted` | `unknown`
- Whether RCA is recommended (not ignored)

The next dashboard refresh may be **green**; the incident must still be visible.

Dedupe: same Deployment + reason within a cooldown (e.g. 5–15 minutes) = **one** incident.

### 5. Dashboard UX (v1)

On the app, show that a pod **restarted / recreated / evicted** (or the best API reason available).

Provide an **RCA** button. Clicking it:

1. Uses the incident (window around `T`, pod/app/namespace).
2. Queries ELK **once**, bounded.
3. Shows a structured RCA panel: kube facts, timeline, matched known issues, sample log lines, **Kibana deep-link**.

If ELK is missing, empty, or denied: say so. Keep kube facts on screen.

### 6. Standalone RCA UI

A separate page in the same UI where the user can enter:

- ELK **index name** (or index pattern)
- **From** / **to** time
- Optional: namespace, app, pod

The same engine searches that index for that window, pattern-matches, and prepares the RCA. Kube facts are optional here.

### 7. ELK query (on demand only)

- Default window for dashboard incidents: e.g. `T−5m` … `T+1m` (configurable).
- Cap hits and bytes; timeout; no parallel tail of all pods.
- Filter by namespace/pod/app when those fields exist in the index.

### 8. Known-issue catalog (configurable)

Detection of “what’s in the logs” is a **config file** (YAML/JSON), not hardcoded engine logic.

Example:

```yaml
- id: java_oom
  title: Java OutOfMemoryError
  severity: high
  match: "OutOfMemoryError|java.lang.OutOfMemoryError"
- id: sql_timeout
  title: Slow / timed-out DB call
  match: "SQLTimeout|query timeout|JDBCException"
- id: gc_thrash
  title: GC pressure
  match: "Full GC|GC overhead"
```

Operators add new known errors by updating this catalog. The engine re-reads it and pattern-matches log lines. Rules should stay **specific** (exception names, not the word `error`).

If nothing matches: still show kube reason + time + a small bucket of ERROR/FATAL lines. Unknown issues remain visible until a rule is added.

### 9. RCA report (v1, no LLM)

Structured output, for example:

- Incident identity and timeline
- Kube reason (or `unknown` / standalone: n/a)
- Patterns that fired: id, title, severity, count, first/last ts, sample lines
- Kibana URL for the same query
- ELK errors (timeout, no hits, auth)

No generated prose in v1.

### 10. Phase 2 — mail (out of v1 build, in scope of the plan)

When a kube-driven incident is recorded:

- Mail (or webhook) to SRE: app, namespace, pod old→new, kube reason, time `T`.
- Link to **this dashboard’s RCA** for that incident.
- Kibana link for the same window.

Do **not** claim “we are working on RCA” unless a background job actually started. While RCA is on-demand, the mail should say the incident is recorded and the dashboard/Kibana links are ready to review.

Skip mail for ignored classes (rollout, manual delete, scale). Dedupe so flaps do not spam.

---

## Load and safety

| Loop | Frequency | Hits the microservice? |
|---|---|---|
| Pods + events in watched NS | ~20s–60s or Watch | No (API server only) |
| HTTP app probes | Not on the RCA watch loop | Avoid |
| ELK `_search` | Only on **RCA click** (or later, one shot per new incident) | No (logging store) |
| Live `oc logs` | Fallback only if ELK unavailable | That pod’s log API only |

Prefer Watch or list-with-resourceVersion over aggressive full lists. Back off if API/ELK is slow. Budget ELK: max docs, max bytes, cooldown on flap.

---

## Technical direction (agreed, not yet implemented)

- **One FastAPI backend**, **one React UI** (dashboard + `/rca`).
- ELK/OpenSearch via existing **`httpx`** `_search` (no new poller).
- Incidents in **SQLite** for UAT (same style as existing local DB).
- Pattern catalog on disk / ConfigMap.
- LLM and mail plug in later on the **same report object**.

---

## Success criteria (v1)

1. After kube replaces or restarts a pod for a **failure**, the dashboard still shows an incident when hops are green.
2. Expected rollouts/manual restarts can be ignored.
3. **RCA** loads ELK for that window and lists catalog matches + samples + Kibana link, without LLM.
4. Standalone form works with only index + time.
5. Watch loop does not poll application logs and does not HTTP-probe apps.

---

## Open points (to confirm at build time)

- Exact Event TTL / how long after replace we can still read kube reason.
- ELK field names in this cluster (`kubernetes.pod_name` vs others).
- Default index pattern and auth (user/password vs API key).
- Cooldown / dedupe window.
- Whether `/rca` is a React route only or also a fully detachable deploy later.
