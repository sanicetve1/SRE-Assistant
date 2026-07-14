# Phase 5 — Passing criteria

## Automated (pytest, FakeLLM, no API cost)

- [ ] Phases 1–4 unchanged: 50/50 still pass.
- [ ] Phase 5 suite passes: 6/6 (`tests/phase05/`).
- [ ] Ambiguous "the other result" (2 candidates) → disambiguation question
      listing both; **LLM never invoked** (TC-28).
- [ ] Reference with no session memory → "repeat the specific value" question;
      LLM never invoked (TC-29).
- [ ] Clarification turn leaves `active_subjects`/`facts` untouched (TC-30).
- [ ] Follow-up "the first one" resolves (0.9) and completes normally (TC-31).
- [ ] Confident references (0.9) still flow to tools — no over-clarifying (TC-32).
- [ ] Deterministic (no-key) mode clarifies too (TC-33).

## Live validation (real key)

- [ ] 4-turn conversation: 8 → 6 → clarification listing both → "the first
      one please" → 9.
- [ ] Logs on the clarification turn show
      `confidence 0.50 below threshold 0.60 -> clarify` and
      `format_answer: clarification question issued`, with **no**
      `agent_think` lines in between.
- [ ] Full suite passes inside the container.

## Non-functional

- [ ] Clarification turns cost $0 (no LLM call) and return in milliseconds.
- [ ] No state schema change; no new dependencies.
