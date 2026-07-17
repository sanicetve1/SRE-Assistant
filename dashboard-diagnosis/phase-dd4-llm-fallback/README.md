# Phase DD4 — LLM fallback for inconclusive (cached)

> **Status:** planned
> **Depends on:** DD3 (background scan + cache)
> **Flag:** `DASHBOARD_LLM_FALLBACK` (default `false`)

## Goal

For the small set of apps the deterministic engine cannot classify (`status == "inconclusive"`), run a bounded LLM assist **inside the background scan** to produce a narrative + suggested plan. Because it runs in the background and is cached, dashboard launch stays instant.

## Steps

| Step | Change | Target path | Notes |
|------|--------|-------------|-------|
| DD4.1 | Bounded LLM fallback | `app/diagnostic/llm_fallback.py` (new) | `build_llm()`; capped apps per scan + per-call timeout; only `inconclusive` |
| DD4.2 | Frontend badge | `index.html` | Mark LLM-derived verdicts distinctly (lower confidence) |

## Guardrails

- Only apps with `status == "inconclusive"` are eligible.
- Max `DASHBOARD_LLM_FALLBACK_MAX_APPS` per scan (default small).
- Per-call timeout; failures degrade to the deterministic `inconclusive` verdict.
- Never runs on the request path — background scan only.
- Output flagged `llm_derived: true` so the UI can distinguish it.

## Out of scope

- Replacing the deterministic engine for catalog causes
- Running the full chat agent per app

## Gate demo

1. An `inconclusive` app gets an LLM narrative + plan after a background scan.
2. Cap + timeout enforced (no unbounded fan-out).
3. Flag off → no LLM calls from the dashboard path.
4. LLM failure → app still shows the deterministic `inconclusive` result.

## Tests

`tests/dashboard_diagnosis/dd4/` — eligibility filter, cap, timeout/failure fallback, flag off = no calls (LLM mocked).
