# Phase 9 — Passing criteria

## Automated (pytest)

- [x] Phases 1–8 unchanged: all prior tests still pass.
- [x] Phase 9 suite passes: 17/17 (`tests/phase09/`).
- [x] Full suite: **110/110** (`pytest tests -q`).
- [x] Each Tier 1 playbook has a unit match test (TC-90–TC-93).
- [x] Symptom/severity facts extracted from pod JSON (TC-96, TC-97).
- [x] `apply_playbook_suggestions` merges without replacing LLM steps (TC-98).
- [x] Math profile leaves reports unchanged (TC-99).
- [x] `format_answer` applies playbooks for OCP only (TC-101, TC-102).
- [x] Graph integration includes playbook text in saved assistant message (TC-103).

## Functional (sandbox, optional)

- [ ] Chat: "list pods in sanicetve1-dev" → Phase 8 report + playbook bullets.
- [ ] `## Suggested next steps` contains `Playbook (...)` lines.
- [ ] Dev UI Tests tab → Run all → 110 passed.

## Non-functional

- [x] No new graph nodes or API fields.
- [x] No new runtime dependencies.
- [x] Playbook catalog is append-only (`PLAYBOOKS` tuple).

## Regression isolation

`tests/conftest.py` still forces `mock-math` by default. Phase 9 tests opt
into OCP via `ocp_env` fixture — Phases 1–6 behavior unchanged.
