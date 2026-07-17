# OCP-Agent Roadmap

> **Last updated:** 2026-07-16 (Diagnostic engine track drafted)  
> **Baseline:** Phases 1–14 complete  
> **Related docs:** [phases/BUILD-ORDER.md](phases/BUILD-ORDER.md) (shipped work), [diagnostic/README.md](diagnostic/README.md) (**root-cause engine** D01–D07), [Architecture-nodes.md](Architecture-nodes.md) (graph design), [architecture.md](architecture.md) (platform/deployment).

This roadmap tracks **what to build next** to move the agent from *informative* (raw cluster data) to *valuable* (actionable investigation guidance). Update this file when a item ships, is deprioritized, or scope changes.

---

## Priority: Diagnostic engine track (next major value)

Chat + dashboard gather evidence, but **root cause and stop/next-probe are still LLM-led**. The dedicated track under [`diagnostic/`](diagnostic/README.md) adds an engine-controlled hop walk + cause catalog **without breaking** Phases 1–14 (modes: `off` → `shadow` → `gather` → `full`).

| Phase | Folder | Outcome |
|-------|--------|---------|
| D01 | [contracts](diagnostic/phase-d01-contracts-fixtures/) | Types + fixtures |
| D02 | [offline scorer](diagnostic/phase-d02-offline-scorer/) | `diagnose()` on fixtures |
| D03 | [shadow](diagnostic/phase-d03-shadow-mode/) | Diagnosis on state; answers unchanged |
| D04 | [engine gather](diagnostic/phase-d04-engine-gather/) | Engine owns `next_probe` |
| D05 | [verdict binding](diagnostic/phase-d05-verdict-binding/) | Report + Copy from `root_cause` |
| D06 | [dashboard seed](diagnostic/phase-d06-dashboard-seed/) | Skip healthy hops from AppFlow |
| D07 | [catalog harden](diagnostic/phase-d07-catalog-hardening/) | Strict app scope + more causes |

**Build order:** [diagnostic/BUILD-ORDER.md](diagnostic/BUILD-ORDER.md) · **Design:** [diagnostic/ARCHITECTURE.md](diagnostic/ARCHITECTURE.md)

Recommended start: **D01** (zero runtime risk). Do not enable mode `full` until D05 gate passes.

---

## Current state (Phase 7)

| Capability | Status |
|------------|--------|
| Read-only OCP investigation via MCP | ✅ Live (sandbox-tested) |
| Multi-turn session memory (`facts`, `active_subjects`) | ✅ |
| Multi-tool loop (sequential + parallel per LLM response) | ✅ Phase 10 prompts + playbook hints |
| Structured answer (finding / evidence / cause / next steps) | ✅ Phase 8 |
| Suggested `oc` commands (copy-paste, not executed) | ✅ Phase 11 |
| Symptom → playbook next steps | ✅ Phase 9 |
| Health dashboard + connection layer | ✅ Phase 12 |
| App flow cards (Route → Pod chain) | ✅ Phase 12 |
| Dashboard evidence + hop `oc` commands | ✅ Phase 13 |
| Route HTTP probe + change context | ✅ Phase 14 |
| Cluster insights correlations | ⬜ Phase 15 |
| **Diagnostic engine (root cause)** | ⬜ [D01–D07](diagnostic/README.md) — drafted |
| Approval + remediation + verify | ⬜ Agent Phase 16 (future) |

**Known sandbox constraints:** `pods_list` at cluster scope fails; agent adapts to `resources_list` per namespace. `namespaces_list` / `nodes_top` may fail without cluster-admin.

---

## Vision

The agent should behave like an **SRE assistant**, not a kubectl wrapper:

1. **Diagnose** — gather evidence with read-only tools *(mostly done)*
2. **Interpret** — structured findings and likely cause grounded in evidence
3. **Guide** — suggested next steps, investigation playbooks, copy-paste commands
4. **Act** — propose fixes; human approves; agent executes and verifies *(later)*

---

## Value ladder (build order)

```mermaid
flowchart LR
    L1[Layer 1 Structured report]
    L2[Layer 2 Playbooks]
    L3[Layer 3 Multi-tool runbooks]
    L4[Layer 4 Suggested commands UI]
    L5[Layer 5 Approval and remediation]

    L1 --> L2 --> L3
    L2 --> L4
    L4 --> L5
```

| Layer | Goal | Effort | Value | Status |
|-------|------|--------|-------|--------|
| **1** | Structured investigation report on every answer | Small | High | ✅ Phase 8 (2026-07-14) |
| **2** | Symptom → next-step playbooks (rules + LLM) | Medium | High | ✅ Phase 9 |
| **3** | Proactive multi-tool investigation prompts | Small | Medium | ✅ Phase 10 |
| **4** | Suggested `oc` commands + UI copy buttons | Small | High | ✅ Phase 11 |
| **5** | Health dashboard (scanner + connection layer) | Medium | High | ✅ Phase 12 |
| **5b** | Dashboard evidence layer (hop details + filters) | Medium | High | ✅ Phase 13 |
| **5c** | Change/traffic probe + cluster insights | Medium | High | Phase 14 ✅ / Phase 15 ⬜ |
| **6** | Approval gate, execute, verify loop | Large | High (prod) | ⬜ Agent Phase 16 |

---

## Phase 8 — Structured investigation output (recommended next)

**Gate:** A failing-or-healthy question returns sections: Finding, Evidence, Assessment, Suggested next steps — not a single prose paragraph.

### Scope

- [x] Extend `OCP_SYSTEM_PROMPT` to require structured sections when issues are found (or always for OCP profile)
- [x] `normalize_ocp_report` in `format_answer` for fallback wrapping
- [x] UI: render `##` sections as styled report blocks
- [x] Tests: `tests/phase08/test_structured_output.py`

### Answer template (target)

```markdown
## Finding
What is wrong, or "no active failure detected"

## Evidence
Bullet citations from tool results (no hallucination)

## Assessment
Likely cause — only if evidence supports it; otherwise "insufficient data"

## Suggested next steps
Numbered actions (tools to run next or oc commands)

## Risk
read-only | needs human approval | destructive (never auto-run in Phase 8)
```

### Touch files

| Area | Path |
|------|------|
| Prompt | `app/agent/prompts.py` |
| Answer formatting | `app/agent/nodes/format_answer.py` |
| SSE events (optional) | `app/web/events.py`, `app/web/static/index.html` |
| Tests | `tests/phase08/` (new) |

---

## Phase 9 — Investigation playbooks ✅

**Gate:** When `CrashLoopBackOff`, `ImagePullBackOff`, etc. appear in facts/evidence, agent appends deterministic next-step suggestions.

### Scope

- [x] `app/agent/playbooks.py` — symptom → `{ next_tools, suggested_commands, explanation }`
- [x] Extend `OCPFactExtractor` to emit `symptom` / `severity` facts from pod status
- [x] `format_answer` merges playbook suggestions into `Suggested next steps`
- [x] Tests per playbook (unit) + one graph integration test

### Starter playbook map

| Symptom | Suggest next |
|---------|----------------|
| `CrashLoopBackOff` | `pods_log`, `events_list`, `pods_get` |
| `ImagePullBackOff` | `pods_get` (image), `oc describe pod` |
| Pod `Completed` (build) | Explain normal; point to Deployment pod |
| All pods Running, app down | `resources_list` Route/Service, `oc get route` |
| No issues found | Route check, optional log tail command |

Docs: [phases/phase-09-playbooks/](phases/phase-09-playbooks/)

---

## Phase 10 — Proactive multi-tool investigation ✅

**Gate:** Question *"Is anything unhealthy in &lt;namespace&gt;?"* can trigger pods + events (+ logs if failing) before final answer.

### Scope

- [x] Prompt guidance: "Do not stop after first tool if symptoms warrant logs/events"
- [x] Playbook hints in `agent_think` memory when symptoms in facts/evidence
- [x] Manual test script in `phases/phase-10-multi-tool/manual-test-steps.md`
- [x] Test: FakeLLM returns two sequential tool rounds then answer

**Note:** Graph already supports up to `MAX_TOOL_ITERATIONS` (default 10). Phase 10 is prompt + playbook hints only — no new nodes.

Docs: [phases/phase-10-multi-tool/](phases/phase-10-multi-tool/)

---

## Phase 11 — Suggested commands (read-only actions) ✅

**Gate:** UI shows copy-to-clipboard `oc` commands derived from session context.

### Scope

- [x] `SuggestedAction` shape: `{ action, command, reason, risk }`
- [x] Generator from facts + playbooks (`build_suggested_actions`)
- [x] SSE `answer` event and `POST /api/chat` include `suggested_actions[]`
- [x] UI: Copy button per command; agent never executes

Docs: [phases/phase-11-suggested-commands/](phases/phase-11-suggested-commands/)

---

## Phase 12 — Health dashboard + connection layer ✅

**Gate:** Dashboard shows pass/warn/fail/no_access cards; platform checks degrade gracefully on restricted RBAC.

### Scope

- [x] `app/connection/` — external kubeconfig/token and in-cluster modes
- [x] `app/scanner/health.py` — platform + namespace health checks
- [x] `GET /api/health`, `GET /api/connection/status`, `GET /api/health/summary`
- [x] Dashboard UI tab with 60s refresh and chat drill-down
- [x] Tests `tests/phase12/`

Docs: [phases/phase-12-dashboard/](phases/phase-12-dashboard/)

---

## Agent Phase 13 — Approval, remediation, verify (production)

**Gate:** Agent proposes a fix → user approves in UI → write tool runs → verify re-checks status.

Aligns with [Architecture-nodes.md §12](Architecture-nodes.md#12-future-nodes-phase-3-preview).

### Scope

- [ ] `approval_gate` node (LangGraph `interrupt`)
- [ ] `execute_remediation` + `verify_outcome` nodes
- [ ] Expand `OCP_RULES` + `ALLOWED_CATEGORIES` for approved write/exec tools
- [ ] Audit log for approved executions
- [ ] UI approval card with diff/summary of proposed action

**Prerequisites:** Non-sandbox cluster or elevated RBAC; explicit policy toggles; security review.

**Not for sandbox demo** until read-only layers 8–11 are solid.

---

## Backlog (not scheduled)

| Item | Notes |
|------|-------|
| Prometheus metrics provider | Architecture phase 2 mention |
| LLM message summarization | `messages_summary` field reserved |
| Permissive MCP tool mode for testing | Env toggle `MCP_POLICY_MODE=permissive` |
| Parallel multi-tool test (single `agent_think` step) | Code supports; no test yet |
| `resources_list` table output in FactExtractor | Today optimized for JSON pod lists |
| ACM / multi-cluster hub provider | Architecture phase 4 |

---

## Demo scenarios (acceptance targets)

Use namespace `sanicetve1-dev` on Developer Sandbox unless noted.

| Scenario | Expected behavior | Target phase |
|----------|-------------------|--------------|
| List pods | Table + assessment (build pod vs app pod) | 8 |
| Healthy app check | Finding: Running; next steps: route + logs if user reports errors | 8, 10 |
| CrashLoopBackOff pod | Finding + logs/events playbook + copy-paste commands | 9, 11 |
| "this pod" follow-up | Memory resolves subject; memory request from prior `pods_get` | ✅ Phase 7 |
| Delete pod request | Refuse read-only; suggest manual command optional | ✅ Phase 7 policy |

---

## How to update this document

1. Change **Last updated** date at the top.
2. Move completed items: `⬜` → `✅` and add completion date inline.
3. Add a row to **Current state** when a phase ships.
4. Create `phases/phase-NN-<name>/` folder (README, test-cases, passing-criteria) when starting implementation — mirror [BUILD-ORDER.md](phases/BUILD-ORDER.md) convention.
5. Link PRs or commits in phase READMEs, not here (keep roadmap concise).

### Git push after each phase

```powershell
.\scripts\phase-git-push.ps1 -Message "Phase N — short description"
```

Runs pytest, `scripts/verify-no-secrets.ps1`, commit, and push to [github.com/sanicetve1/SRE-Assistant](https://github.com/sanicetve1/SRE-Assistant).

---

## Quick reference: where things live today

| Concern | Location |
|---------|----------|
| Graph loop / iteration cap | `app/agent/graph.py`, `MAX_TOOL_ITERATIONS` in `.env` |
| OCP tools allowlist | `app/tools/ocp_tools.py`, `app/tools/policy_rules.py` |
| MCP session client | `app/tools/mcp_client.py` |
| Session memory | `app/agent/fact_extractor.py`, `save_session` node |
| User-facing API | `app/web/server.py`, SSE in `app/web/events.py` |
| Local OCP MCP + agent | `docker compose --profile ocp up -d` |

---

## Decision log

| Date | Decision |
|------|----------|
| 2026-07-14 | Phases 1–7 complete; next focus on structured output (Phase 8) before remediation |
| 2026-07-14 | Sandbox: keep write/exec blocked; suggested commands are manual copy-paste only |
| 2026-07-14 | `pods_list` adapter to `resources_list` for namespace-scoped listing on restricted RBAC |
