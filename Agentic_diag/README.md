# Agentic Deep Diagnosis Plan

This folder defines a phased rollout for **agentic deep diagnosis** on top of the current deterministic dashboard.

## Goal

Add read-only MCP-powered deep investigation for failing apps without breaking the existing dashboard behavior.

## Safety Contract

- Existing deterministic flow remains the default.
- Agentic diagnosis is gated by `.env` flags and can be disabled instantly.
- Read-only MCP tools only (no mutate operations).
- Bounded runtime budgets and call budgets per app.
- Human approval gate for sensitive command paths.
- Approval/reject audit logs persisted for later learning/review.

## Feature Flags (proposed)

```env
# master switch
DASHBOARD_AGENTIC_DIAG=false

# app-level budgets (per failed app investigation job)
DASHBOARD_AGENTIC_APP_MAX_TIME_SEC=45
DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS=10
DASHBOARD_AGENTIC_APP_MAX_RETRIES=1

# scheduler controls
DASHBOARD_AGENTIC_MAX_CONCURRENCY=3
DASHBOARD_AGENTIC_QUEUE_TTL_SEC=300

# behavior controls
DASHBOARD_AGENTIC_ONLY_FAILED=true
DASHBOARD_AGENTIC_PROGRESSIVE_UPDATES=true
```

When `DASHBOARD_AGENTIC_DIAG=false`, dashboard behavior should be byte-compatible with today (except harmless metadata additions).

## Design Contract (AD11+)

- **Deterministic engine + startup triage remain the base** (root cause + operator actions).
- LLM is a **copilot**: synthesizes conflicts, requests targeted reads, phrases gated fixes.
- Human approval required for every non-read/write/delete command.
- Evidence pack must include what the dashboard already computed — do not underfeed the reasoner.

## Build Strategy

Implement in small phases under `Agentic_diag/phases/` with:

1. scope
2. implementation tasks
3. pass criteria
4. real test cases
5. rollback notes

Use `Agentic_diag/BUILD-ORDER.md` for sequence.

## Related plans

| Doc | Focus |
|-----|--------|
| [BUILD-ORDER.md](./BUILD-ORDER.md) | AD0–AD14 agentic job/queue phases |
| [REMEDIATION-PLAYBOOKS-PLAN.md](./REMEDIATION-PLAYBOOKS-PLAN.md) | Playbooks + live reads (RP0–RP5 done; RP4 LLM adapt pending) |
| [SRE-ASSISTANT-NEXT-PLAN.md](./SRE-ASSISTANT-NEXT-PLAN.md) | **Next high-leverage track** SA0–SA7 (enrichment validation → close loop → RP4) |
