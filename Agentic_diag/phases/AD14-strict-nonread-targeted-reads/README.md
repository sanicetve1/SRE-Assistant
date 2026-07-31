# AD14 — Strict Non-Read + Targeted Reads

## Scope

When cause is clear after LLM or replan, require `non_read_action` with a concrete
command (not vague “check deployment”). When LLM asks for more evidence, perform
**targeted** additional reads against gaps, and prefer engine operator_actions.

## Implementation Tasks

1. Post-process LLM output: if pack has clear no_pods/scaled_to_zero and LLM said `done`
   with only advisory text, upgrade to `non_read_action` using operator_actions or
   generated `oc scale`.
2. Map `next_reads` to gaps (e.g. missing rollout → pods_get / resources), avoid
   redundant re-listing of the same tools already in the initial pack.
3. On budget exhaustion, fall back to deterministic operator_actions on the card.
4. Keep human approval mandatory for all non-read commands.

## Pass Criteria

- Clear no-pods cases never end as advisory-only `complete` without approval opportunity.
- Extra reads skip tools already used in the initial evidence pack when possible.
- Reject path still replans with read-only alternate.
- Full pytest green; Docker deploy validates endpoints.

## Real Test Cases

1. LLM returns done + “check replicas” but pack has no_pods → upgraded to needs_approval + scale.
2. next_reads=[pods_list] after pods_list already used → skip or substitute pods_get.
3. Budget exhaustion attaches diagnosis operator_actions as findings.

## Rollback

Disable post-process upgrade; keep LLM intent as-is.