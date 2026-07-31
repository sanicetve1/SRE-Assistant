# AD12 — Deterministic Sufficiency Gate

## Scope

Before calling the LLM, run a deterministic sufficiency check on the evidence pack.
If cause + action are already clear from engine/triage/rollout, propose a gated
non-read command without requiring LLM synthesis.

## Implementation Tasks

1. Add `assess_sufficiency(pack) -> {sufficient, root_cause, command, risk, rationale}`.
2. Clear cases: `scaled_to_zero`, `no_pods` with replicas=0 / no pods, image_pull with clear signal.
3. Prefer diagnosis `operator_actions` commands when they are write/scale/delete.
4. On sufficient → set `needs_approval` with command/reason/risk/impact.
5. On insufficient → call LLM with full pack (existing loop).

## Pass Criteria

- Clear `scaled_to_zero` / `no_pods` cases enter `needs_approval` without LLM (or with LLM only as optional narrate).
- Insufficient / inconclusive cases still call LLM.
- Approve/Reject UI appears for sufficiency-gated proposals.
- Deterministic engine remains source of truth; LLM is not required for clear fixes.

## Real Test Cases

1. Pack with root_cause=scaled_to_zero + rollout.desired=0 → needs_approval + oc scale.
2. Pack with inconclusive diagnosis → LLM path still invoked.
3. Operator_actions with write command preferred over generic advice.

## Rollback

Disable sufficiency gate via early-return; always call LLM as before.