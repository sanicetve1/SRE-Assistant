# Agentic Deep Diagnosis Build Order

Build these phases in order. Each phase must pass before moving to the next.

## Phase AD0 — Contracts + Flags (no behavior change)

- Define schemas and `.env` config contract.
- Add no-op plumbing so toggles can be parsed safely.
- **No dashboard output changes** when disabled.

## Phase AD1 — Job Model + In-Memory Queue (local baseline)

- Add async per-app job state machine (queued/running/done/error/timeout).
- Trigger jobs only for failed/warn apps.
- Keep this phase in-memory only for fast iteration.

## Phase AD2 — Read-Only MCP Tool Policy + Execution Budget

- Add strict MCP allowlist and per-app tool/time budgets.
- Enforce max calls and timeout at runtime.

## Phase AD3 — Progressive UI Status on App Cards

- Show `deep check queued/running/complete/timeout`.
- Render lightweight findings section from agent output.

## Phase AD4 — Shared Namespace Evidence Pass

- Add namespace-wide shared evidence snapshot to reduce duplicate MCP calls.
- Per-app jobs consume shared snapshot first, then optional app-specific calls.

## Phase AD5 — Redis Queue/State Upgrade (production)

- Replace in-memory job state with Redis-backed queue/state.
- Add dedupe lock + TTL + crash-safe resume semantics.

## Phase AD6 — Hardening + Observability

- Metrics, tracing, retry/backoff polish, chaos/error-path tests.
- Runbook for rollback and feature-flag fallback.

## Phase AD7 — Manual Trigger UX (per app)

- Do not auto-run all failed apps by default.
- Add per-card `Run agent analysis` control.
- Keep deep-analysis queue user-driven.

## Phase AD8 — Step Timeline Visibility

- Stream/show step-by-step investigation timeline on app card.
- Include tool used and rationale for each step.

## Phase AD9 — Human Approval Gate

- If agent needs sensitive/non-read command, request approval.
- Provide Approve/Reject actions in UI with persisted decision logs.
- Rejected path must continue with alternate read-only conclusions.

## Phase AD10 — Approval Audit + Learning Feed

- Persist approve/reject decisions with app/namespace context.
- Expose retrieval/export path so future learning/ranking can consume it.

## Phase AD11 — Rich Evidence Pack

- Build a full evidence pack from diagnosis, hops, startup triage, rollout, events.
- Feed that pack into the reasoner (deterministic data first; LLM second).

## Phase AD12 — Deterministic Sufficiency Gate

- If engine/triage/rollout already make the fix clear, propose gated non-read action
  before (or without needing) LLM synthesis.

## Phase AD13 — Progressive Live Step Updates

- Persist steps as they run; UI polls and shows Step 1 → Step 2 live (not end flash only).

## Phase AD14 — Strict Non-Read + Targeted Reads

- Upgrade clear causes from advisory “check …” to gated `oc scale`/write proposals.
- Extra reads target gaps; budget exhaustion falls back to deterministic actions.
