# Phase 3 — Passing criteria

## Automated (pytest, no API key needed)

- [ ] Phases 1+2 unchanged: 30/30 still pass.
- [ ] Phase 3 suite passes: 7/7 (`tests/phase03/`).
- [ ] Tool-name sanitization round-trips (`mock-math:add` ↔ `mock-math__add`) (TC-17).
- [ ] Direct answer without tools; tools were offered to the model (TC-18).
- [ ] One tool round: model's second call sees the result as a ToolMessage; final answer saved (TC-19).
- [ ] Iteration cap: loop stops at `MAX_TOOL_ITERATIONS`, fallback surfaces gathered evidence (TC-20).
- [ ] Model-requested unknown tool is policy-denied and the error is fed back to the model (TC-21).
- [ ] Turn 2 prompt contains turn 1 conversation — session memory reaches the LLM (TC-22).
- [ ] No test ever contacts OpenAI (autouse key-blanking fixture).

## Live validation (real key in `.env`)

- [ ] `/api/info` reports `mode: llm` with the configured model.
- [ ] **Gate:** "what is 5 plus 3?" → answer contains 8, produced via `mock-math:add`
      (verify in container logs: `agent_think: requested … run_tools: … ok=True`).
- [ ] Follow-up "subtract 2 from that result" → 6 (context from chat history).
- [ ] Greeting → direct answer, no tool calls.
- [ ] Full test suite still passes inside the container with the key present.

## Non-functional

- [ ] Removing the key reverts to the deterministic Phase 2 graph (no crash).
- [ ] `.env` is gitignored and docker-ignored; key never baked into the image.
