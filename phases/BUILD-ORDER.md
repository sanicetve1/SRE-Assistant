# Build Order — Phases 1–15

One-page map of implementation order, dependencies, and milestone gates.

```mermaid
flowchart LR
    P1[Phase1 Session]
    P2[Phase2 Tools]
    P3[Phase3 LLM]
    P4[Phase4 ResolveFacts]
    P5[Phase5 Clarify]
    P6[Phase6 API]
    P7[Phase7 OCP MCP]
    P8[Phase8 Reports]
    P9[Phase9 Playbooks]
    P10[Phase10 MultiTool]
    P11[Phase11 Commands]
    P12[Phase12 Dashboard]
    P13[Phase13 Evidence]
    P14[Phase14 ChangeTraffic]
    P15[Phase15 ClusterInsights]

    P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7 --> P8 --> P9 --> P10 --> P11 --> P12
    P12 --> P13 --> P14
    P13 --> P15
    P14 --> P15
```

**Parallel track (does not replace 1–15):** [Diagnostic engine D01–D07](../diagnostic/BUILD-ORDER.md) — root-cause control plane; enable via mode flags so Phases 1–14 keep working.

**Parallel track:** [App card enrichment AE1–AE10](../app-card-enrichment/BUILD-ORDER.md) — collapsible App/Platform metrics on dashboard cards (`APP_CARD_ENRICHMENT`).

---

## Phase summary

| Phase | Builds | Requires | Gate to proceed |
|-------|--------|----------|-----------------|
| **1** | `state.py`, `SessionStore`, `load_session`, `save_session`, graph skeleton | Python 3.12+, LangGraph | Two turns same `thread_id` restore state |
| **2** | `MockMathProvider`, registry, policy, `run_tools`, `select_tools` | Phase 1 | Tools execute; policy blocks unknown tool |
| **3** | `agent_think`, `format_answer`, LLM client, prompts | Phase 2 + LLM API key | "5 plus 3" returns 8 |
| **4** | `resolve_references`, `FactExtractor` (math profile) | Phase 3 | Turn 2 uses session memory |
| **5** | Low-confidence clarification routing | Phase 4 | Ambiguous question triggers clarification |
| **6** | FastAPI `/api/chat`, SSE events | Phase 5 | API stream works end-to-end |
| **7** | `OCPMCPProvider`, ocp FactExtractor profile | Phase 6 + openshift-mcp-server | Real cluster query works |
| **8** | Structured OCP report sections | Phase 7 | Finding/Evidence/Assessment/Risk template |
| **9** | `playbooks.py`, symptom facts, merge into Suggested next steps | Phase 8 | Playbook text in OCP answers; 110 tests pass |
| **10** | Multi-tool prompt + playbook hints in `agent_think` | Phase 9 | 2+ tools on health questions; 122 tests pass |
| **11** | `SuggestedAction` + copy-paste `oc` in SSE/UI | Phase 10 | Copy buttons; 130 tests pass |
| **12** | Connection layer + `HealthScanner` + dashboard UI | Phase 11 | Health cards; app flow trees; no_access graceful |
| **13** | Dashboard evidence layer (hop details + `oc` copy) | Phase 12 | Expand fail/warn hops; filters; insight line |
| **14** | Change context + route HTTP probe | Phase 13 | `flow-degraded` traffic warn; rollout metadata |
| **15** | Cluster insights (correlations + event rollup) | Phase 13 | Shared-node pattern; apps at risk on Cluster tab |

---

## Milestone gates (demo checkpoints)

### Gate A — after Phase 1

Demo: run two CLI turns on same `thread_id`; show `turn_count=2` and accumulated `messages_recent`.

No LLM cost. Proves session layer works.

### Gate B — after Phase 4 (recommended stop-before-OCP)

Demo: three-turn math conversation:

1. "What is 5 plus 3?" → 8
2. "Subtract 2 from that" → 6
3. "Add 10 to the first result" → clarification

Proves full agent behavior with mock tools. **Swap to OCP at Phase 7 only.**

### Gate C — after Phase 7

Demo: real OCP investigation question via same graph.

### Gate D — after Phase 9

Demo: OCP investigation answer includes deterministic `Playbook (...)` steps in
`## Suggested next steps` when symptoms or healthy patterns are detected.

### Gate E — after Phase 10

Demo: "Is anything unhealthy in &lt;namespace&gt;?" shows **2+ tool_call chips**
(pods + events/logs) before the Phase 8 answer.

### Gate F — after Phase 11

Demo: Investigation answer shows **Suggested commands** with working **Copy**
buttons for `oc logs`, `oc describe pod`, etc.

### Gate G — after Phase 12

Demo: **Dashboard** tab shows health cards for `WATCH_NAMESPACES`; failing
`test-imagepull` pod is **fail**; cluster operators show **no access** on sandbox;
click card drills into chat.

### Gate H — after Phase 13

Demo: **Apps** tab filter **Failing**; expand `flow-broken` **Pods** hop with
evidence + copy `oc describe pod`; insight line visible.

### Gate I — after Phase 14

Demo: `flow-degraded` shows **Route traffic** warn with HTTP probe enabled.

### Gate J — after Phase 15

Demo: **Cluster** tab shows correlations (shared node / event spike) and apps at risk.

---

## What each phase explicitly excludes

| Phase | Not in scope |
|-------|--------------|
| 1 | LLM, tools, FactExtractor, API |
| 2 | LLM, resolve_references, FactExtractor |
| 3 | resolve_references, FactExtractor, multi-turn entity memory |
| 4 | Clarification path, API, OCP |
| 5 | API, OCP |
| 6 | OCP MCP |
| 7 | Dashboard, connection layer (separate per architecture.md) |
| 8 | Playbooks, copy-paste commands, multi-tool prompt policy |
| 9 | Auto tool chaining, SSE command chips, dashboard scanner |
| 10 | Copy-paste commands, select_tools playbook filtering, auto-run tools without LLM |
| 11 | Command execution, write/exec remediation, dashboard |
| 12 | Command execution, write/exec remediation, dashboard |
| 13 | HTTP route probe, rollout history charts, LLM summaries |
| 14 | Prometheus, continuous probing, multi-cluster |
| 15 | ML anomaly detection, live event tail |

---

## Layer mapping

| Architecture layer | Introduced in |
|--------------------|---------------|
| Layer 1 — Graph nodes | Phase 1 (skeleton) → Phase 3–5 (full) |
| Layer 2 — Tool router | Phase 2 |
| Layer 3 — Providers | Phase 2 (mock-math) → Phase 7 (ocp-mcp) |
| SessionStore | Phase 1 |
| FactExtractor | Phase 4 |
| Investigation playbooks | Phase 9 |
| Multi-tool investigation hints | Phase 10 |
| Suggested oc commands (SSE/UI) | Phase 11 |
| Health dashboard + connection layer | Phase 12 |
| App flow cards (Route → Pod chain) | Phase 12 |
| Dashboard evidence + hop `oc` commands | Phase 13 |
| Route HTTP probe + change context | Phase 14 |
| Cluster insights correlations | Phase 15 |

---

## Rollback between phases

Each phase folder has its own `rollback-plan.md`. General rule:

- Phases are **sequential commits** — revert the phase commit to roll back
- Phase 1 rollback is safe — no later phase code exists until that phase is implemented
- Do not start Phase N+1 until Phase N passing criteria are met
