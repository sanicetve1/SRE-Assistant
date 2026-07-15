# Phase 10 — Passing criteria

## Automated (pytest)

- [x] Phases 1–9 unchanged: all prior tests still pass.
- [x] Phase 10 suite passes: 9/9 (`tests/phase10/`).
- [x] Full suite: **122/122** (`pytest tests -q`).
- [x] Playbook hint block lists pending tools after `pods_list` only (TC-113).
- [x] Math profile does not get playbook hints (TC-114).
- [x] OCP prompt includes investigation depth rules (TC-115).
- [x] Graph runs two MCP tools before answer when FakeLLM scripted (TC-116).
- [x] Second `agent_think` prompt includes active playbook hints (TC-117).

## Functional (sandbox)

- [ ] Test pods deployed (`scripts/sandbox-test-workloads/deploy.ps1`)
- [ ] Ask: "Is anything unhealthy in sanicetve1-dev?" → 2+ tool chips
- [ ] Ask: "Investigate test-crashloop" → pods + logs and/or events
- [ ] Phase 9 playbooks still appear in Suggested next steps

## Non-functional

- [x] No new graph nodes or API fields.
- [x] No new env vars.
