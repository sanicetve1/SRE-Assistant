# Phase 4 — Test results log

## Run 1 — 2026-07-14 (local venv, Windows)

- Command: `.\.venv\Scripts\python -m pytest tests -q`
- Result: **50 passed** in 0.71s (10 + 20 + 7 + 13)
- No regressions in Phases 1–3.

## Run 2 — 2026-07-14 (Docker, real key present)

- Image: `ocp-agent:phase4`
- Via dev UI test endpoint, suite=all
- Result: **50 passed** in 0.48s (FakeLLM + key-blanking fixture — $0 spent)

## Live Gate B validation — 2026-07-14 (gpt-4o-mini)

Thread `anonymous:p4-gate`, three consecutive turns:

| Turn | Question | Answer | Verified in logs |
|------|----------|--------|------------------|
| 1 | what is 5 plus 3? | "5 plus 3 is 8." | `resolve_references: no references (1.00)` → add tool → `extracted 1 fact(s)` |
| 2 | subtract 2 from that | "Subtracting 2 from 8 gives you 6." | `1 hint(s), confidence=0.90, top=result 8` → subtract tool |
| 3 | add 10 to the first result | "Adding 10 to the **first result (8)** gives you **18**." | `1 hint(s), confidence=0.90, top=result 8` (ordinal_first — NOT the latest result 6) |

Post-conversation state: `active_subjects = [18, 6, 8]` (newest first),
`facts = 3`.

Turn 3 is the decisive check: the hint correctly pinned "first result" to 8
even though the most recent result was 6.

## Verdict

**PHASE 4 PASSED — 2026-07-14** (Gate B reached — recommended checkpoint before OCP)
