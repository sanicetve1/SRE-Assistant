# Agentic Remediation Playbooks — Build Order

**Status:** RP0–RP5 implemented — playbooks cover all `CauseId` values  
(flags: `DASHBOARD_AGENTIC_REMEDIATION_PLAN`, `DASHBOARD_AGENTIC_LIVE_MCP_READS`)  
**Depends on:** Deterministic engine (working), existing agentic job/UI skeleton, live cluster reads  
**Does not replace:** Dashboard hop diagnosis / cause catalog (those stay source of truth)

---

## Product goal

After deterministic detection, **Run agent analysis** must produce a **full troubleshooting roadmap**, not a single command.

```text
Deterministic engine  →  what failed + why + evidence
Agent analysis        →  ordered next steps (mostly read/verify)
Approve gate          →  ONLY oc scale / oc delete pod
```

LLM may investigate with **real read-only MCP calls** when evidence is incomplete.  
LLM must **not** invent root cause when the engine already has one.

---

## Non-goals (this track)

- Approve/reject for advisory or read steps
- Write/mutate tools beyond existing allowlist (`scale`, `delete pod`)
- Replacing deterministic diagnosis with LLM guessing
- Redis/HA rewrite of the job queue
- Building playbooks for every cause on day one

---

## Design principles

1. **Engine is truth** — `root_cause` / confidence / evidence come from deterministic diagnosis.
2. **Playbooks are structure** — each cause has a default ordered plan.
3. **MCP is for gaps** — live reads only when pack is incomplete or a step requires fresh data.
4. **LLM is planner/narrator** — adapts wording, chooses which read to run next, fills summary; stays inside playbook rails.
5. **Mutate stays gated** — only `oc scale` / `oc delete pod` require Approve.
6. **Budgets stay real** — max time / max MCP read calls / concurrency remain; no fake call counters.

---

## Target UX (what “done” looks like)

On a failing card after **Run agent analysis**:

```text
Agent analysis · complete
Root cause: crash_loop (from engine, conf 0.96)

Troubleshooting plan
1. [read]    Confirm last termination / exit code
             oc describe pod/...
             Expected: OOMKilled vs Error
2. [read]    Inspect recent logs for stack/config error
             oc logs ...
3. [read]    Verify image + pull secret
4. [verify]  Check ConfigMap/Secret key mounts
5. [mutate]  Recreate pod after fix   ← Approve required
6. [verify]  Re-check endpoints / Ready
7. [next]    If still failing → rollback revision / escalate
```

Approve/Reject UI appears **only** on mutate steps.  
All other steps are guidance (copy command / already executed read results).

---

## Output contract (new)

Add structured plan on `agentic_diag` (additive; keep old fields for compat):

```yaml
remediation_plan:
  root_cause: crash_loop          # from engine unless inconclusive
  summary: "..."
  confidence: 0.9
  steps:
    - id: "1"
      kind: read | verify | mutate | advisory
      title: "..."
      why: "..."
      command: "oc ..."            # optional
      expected: "..."              # optional
      requires_approval: false
      status: suggested | running | done | blocked | skipped
      result: "..."                # filled after live read
  mutate_candidates:               # subset needing Approve
    - step_id: "5"
      command: "oc delete pod ..."
```

Legacy `findings[].suggestion` can remain as a one-line summary pointing at the plan.

---

## Phase slices (implement one at a time)

### RP0 — Contracts + flag (no behavior change)

**Goal:** Define schema + feature flag without changing UX.

- Add `RemediationStep` / `RemediationPlan` to schemas
- Flag: `DASHBOARD_AGENTIC_REMEDIATION_PLAN=false` (default off)
- Docs only + schema tests

**Pass:** Flag off → byte-compatible agentic UI/behavior.

---

### RP1 — Deterministic playbooks (no MCP, no LLM required)

**Goal:** Replace “one suggestion” with a real multi-step plan from cause ID.

Ship playbooks for:

| Cause | Playbook focus |
|-------|----------------|
| `crash_loop` | terminate reason → logs → image → config → recreate pod |
| `image_pull` | image ref → pull secret → describe → recreate |
| `selector_mismatch` | compare labels → fix selector → verify endpoints |

Implementation:

- `app/agentic_diag/playbooks/` registry keyed by `CauseId`
- Job attaches `remediation_plan` from engine `root_cause` + evidence pack
- Sufficiency gate **no longer ends** the job with a single command; it may mark a mutate step as `requires_approval`

**Pass:** Crashloop job shows ≥5 ordered steps; mutate step flagged; no live MCP yet.

**UI:** Render plan list under agent analysis (read-only display).

---

### RP2 — Approve only mutate (scale / delete pod)

**Goal:** Remove approve noise from advisory flow.

- Job status `complete` when plan is ready (even if mutate steps pending)
- Approve UI only when user acts on a mutate step (or plan contains pending mutate)
- Reject does not discard the whole plan — only declines that mutate
- Keep existing execute allowlist: `oc scale`, `oc delete pod` only

**Pass:** Crashloop plan visible without forcing Approve first; Approve appears only on delete/scale step.

---

### RP3 — Live MCP read investigation

**Goal:** Replace simulated tool accounting with real read calls.

- When a playbook step is `kind: read`/`verify`, execute live cluster reads (agent kube client; MCP fallback)
- Record `result` on the step from actual cluster output (truncated)
- Keep budgets: `DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS`, time limit
- Read-only allowlist only (no writes)

**Implemented:** flag `DASHBOARD_AGENTIC_LIVE_MCP_READS` (+ remediation plan flag).

**Pass:** For `sre-crashloop`, step “Inspect logs” shows real log excerpt in `result`, not a fake step title.

---

### RP4 — LLM plan adaptation (still rails-bound)

**Goal:** LLM improves the plan using engine evidence + MCP results.

Prompt contract:

- Input: evidence pack + playbook skeleton + MCP step results
- Output: updated `remediation_plan` JSON (same schema)
- Must keep engine `root_cause` unless engine was `inconclusive`
- May reorder/skip/add **read/verify** steps within allowlist
- May only propose mutate commands that match scale/delete allowlist

Fallback: if LLM unavailable, keep RP1 deterministic playbook.

**Pass:** With LLM on, crashloop plan mentions concrete exit/log evidence from MCP results; without LLM, deterministic playbook still works.

---

### RP5 — Expand playbooks (product breadth)

Add playbooks for:

- `readiness_failing`
- `scaled_to_zero`
- `route_not_admitted`
- `port_mismatch`
- `oom_killed` (can specialize crash_loop)

**Pass:** Each cause has ≥4 useful steps and at least one verify step.

---

## Explicitly deferred

| Item | Why later |
|------|-----------|
| Approve for ConfigMap edits / route changes | Too broad; handoff-only for now |
| Free-form LLM tool inventing | Unsafe; stay playbook-bound |
| Redis job queue | Not required for playbook value |
| Auto-running all failed apps | Keep manual **Run agent analysis** |
| Secret value reads | Metadata/keys only unless policy allows |

---

## Why budgets remain (but change meaning)

| Old | New |
|-----|-----|
| Fake increments to look busy | Real MCP call count |
| End investigation early with one cmd | Cap exploration; still return full plan |

Defaults (keep existing unless tuned):

- `DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS=10`
- `DASHBOARD_AGENTIC_APP_MAX_TIME_SEC=45`

---

## Test strategy (per slice)

- Unit: playbook selection by cause
- Unit: plan schema validation
- Integration: crashloop sandbox card → plan steps present
- Integration: MCP read step populates `result` (fake MCP client in tests)
- UI marker tests: remediation plan section renders
- Regression: flag off → old agentic behavior

Sandbox validation apps already available:

- `sre-crashloop`
- `sre-image-pull`
- `sre-selector-mismatch`

---

## Suggested implementation sequence

```text
RP0 contracts/flag
 ↓
RP1 deterministic playbooks + UI plan render   ← biggest UX win
 ↓
RP2 approve-only-mutate
 ↓
RP3 live MCP reads
 ↓
RP4 LLM adaptation
 ↓
RP5 more causes
```

Estimate (order-of-magnitude):

- RP0–RP1: fastest visible improvement (plan without waiting on MCP)
- RP2: small behavior change
- RP3: hardest / highest value (“real agent”)
- RP4: quality multiplier
- RP5: breadth

---

## Success criteria for the track

You should be able to say:

> For a crashloop app, agent analysis gives me a clear 6+ step troubleshooting roadmap grounded in our engine, can pull real logs via MCP when needed, and only asks me to Approve when it wants to delete a pod or scale.

If that sentence is true, this track is done for v1.

---

## Open decisions for reviewer

Please confirm or adjust:

1. **Start cause set:** `crash_loop`, `image_pull`, `selector_mismatch` — OK?
2. **Approve scope:** only `oc scale` + `oc delete pod` — OK?
3. **Job completion:** plan can be `complete` while mutate steps still need approval — OK?
4. **Flag default:** off until RP1+RP2 pass, then enable in `.env` for sandbox — OK?
5. **LLM required?** RP1 works without LLM; RP4 optional enhancement — OK?

---

## Rollback

- Set `DASHBOARD_AGENTIC_REMEDIATION_PLAN=false`
- Existing findings/suggestion path remains
- No change to deterministic dashboard diagnosis
