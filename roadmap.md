# OCP-Agent Roadmap

> **Last updated:** 2026-07-14  
> **Baseline:** Phases 1–7 complete (session, tools, LLM, memory, clarification, SSE API, OCP MCP).  
> **Related docs:** [phases/BUILD-ORDER.md](phases/BUILD-ORDER.md) (shipped work), [Architecture-nodes.md](Architecture-nodes.md) (graph design), [architecture.md](architecture.md) (platform/deployment).

This roadmap tracks **what to build next** to move the agent from *informative* (raw cluster data) to *valuable* (actionable investigation guidance). Update this file when a item ships, is deprioritized, or scope changes.

---

## Current state (Phase 7)

| Capability | Status |
|------------|--------|
| Read-only OCP investigation via MCP | ✅ Live (sandbox-tested) |
| Multi-turn session memory (`facts`, `active_subjects`) | ✅ |
| Multi-tool loop (sequential + parallel per LLM response) | ✅ Code supports; prompts often use one tool |
| Structured answer (finding / evidence / cause / next steps) | ⬜ Designed in Architecture-nodes §5, not implemented |
| Suggested `oc` commands (copy-paste, not executed) | ⬜ Designed, not implemented |
| Symptom → playbook next steps | ⬜ Not started |
| Approval + remediation + verify | ⬜ Architecture §12 (future agent phase) |
| Dashboard / connection layer | ⬜ Out of scope per architecture.md |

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
| **1** | Structured investigation report on every answer | Small | High | ⬜ Planned (Phase 8) |
| **2** | Symptom → next-step playbooks (rules + LLM) | Medium | High | ⬜ Planned |
| **3** | Proactive multi-tool investigation prompts | Small | Medium | ⬜ Planned |
| **4** | Suggested `oc` commands + UI copy buttons | Small | High | ⬜ Planned |
| **5** | Approval gate, execute, verify loop | Large | High (prod) | ⬜ Future |

---

## Phase 8 — Structured investigation output (recommended next)

**Gate:** A failing-or-healthy question returns sections: Finding, Evidence, Assessment, Suggested next steps — not a single prose paragraph.

### Scope

- [ ] Extend `OCP_SYSTEM_PROMPT` to require structured sections when issues are found (or always for OCP profile)
- [ ] Optional `synthesize_findings` node or enrich `format_answer` to normalize layout
- [ ] SSE/UI: render sections as distinct blocks (Finding / Next steps)
- [ ] Tests: FakeLLM + canned unhealthy pod evidence → assert sections present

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

## Phase 9 — Investigation playbooks

**Gate:** When `CrashLoopBackOff`, `ImagePullBackOff`, etc. appear in facts/evidence, agent appends deterministic next-step suggestions.

### Scope

- [ ] `app/agent/playbooks.py` — symptom → `{ next_tools, suggested_commands, explanation }`
- [ ] Extend `OCPFactExtractor` to emit `symptom` / `severity` facts from pod status
- [ ] `format_answer` or post-turn hook merges playbook suggestions into `Suggested next steps`
- [ ] Tests per playbook (unit) + one graph integration test

### Starter playbook map

| Symptom | Suggest next |
|---------|----------------|
| `CrashLoopBackOff` | `pods_log`, `events_list`, `pods_get` |
| `ImagePullBackOff` | `pods_get` (image), `oc describe pod` |
| Pod `Completed` (build) | Explain normal; point to Deployment pod |
| All pods Running, app down | `resources_list` Route/Service, `oc get route` |
| No issues found | Route check, optional log tail command |

---

## Phase 10 — Proactive multi-tool investigation

**Gate:** Question *"Is anything unhealthy in &lt;namespace&gt;?"* triggers pods + events (+ logs if failing) before final answer without user asking for each step.

### Scope

- [ ] Prompt guidance: "Do not stop after first tool if symptoms warrant logs/events"
- [ ] Optional: playbook triggers auto-append pending follow-up tools (careful with iteration cap)
- [ ] Manual test script in `phases/phase-10-*/manual-test-steps.md`
- [ ] Test: FakeLLM returns two sequential tool rounds then answer (extend phase03 pattern)

**Note:** Graph already supports up to `MAX_TOOL_ITERATIONS` (default 10). This phase is mostly prompt + playbook policy, not new nodes.

---

## Phase 11 — Suggested commands (read-only actions)

**Gate:** UI shows copy-to-clipboard `oc` / `kubectl` commands derived from session context (pod name, namespace).

### Scope

- [ ] `SuggestedAction` shape in state or answer payload: `{ action, command, reason, risk }`
- [ ] Generator from facts + active_subjects (no LLM required for basic commands)
- [ ] API: include `suggested_actions[]` in `/api/chat` and SSE `answer` event
- [ ] UI: button per command; never execute from agent in this phase

### Example

```
oc logs -n sanicetve1-dev code-with-quarkus-7fc9777bc7-vkdpp --tail=50
```

---

## Phase 12 — Approval, remediation, verify (production)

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
