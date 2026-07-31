# AD11 — Rich Evidence Pack

## Scope

Feed the reasoner the full deterministic package already on the app card:
diagnosis, hop evidence, startup triage, rollout, events, and operator actions.
No new cluster reads in this phase — pack from existing payload only.

## Implementation Tasks

1. Add `build_evidence_pack(app_payload, shared)` helper.
2. Include: `diagnosis` (root_cause, confidence, status, evidence, operator_actions),
   failing + pass hop summaries with evidence, `startup_triage`, `rollout`,
   warning events, pods summary, gaps list.
3. Wire manager to pass this pack into `reason_over_evidence`.
4. Keep feature-flag safe; no behavior change when agentic is off.

## Pass Criteria

- Evidence pack contains `diagnosis.root_cause` when present on the app.
- Pack includes `operator_actions` when diagnosis has them.
- Pack includes `rollout` when enrichment has it.
- Pack includes `gaps` (list) describing missing fields.
- Existing tests still pass; agentic-off path unchanged.

## Real Test Cases

1. App with diagnosis `scaled_to_zero` + rollout desired=0 → pack has both.
2. App with only hops (no diagnosis) → pack still builds; gaps notes missing diagnosis.
3. Pack JSON is serializable and used as LLM input.

## Rollback

Revert evidence-pack helper; manager falls back to thin payload fields.