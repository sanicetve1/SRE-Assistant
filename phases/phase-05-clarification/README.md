# Phase 5 — Clarification path

> **Depends on:** Phase 4 (resolve_references + FactExtractor) — PASSED 2026-07-14
> **Unlocks:** Phase 6 (FastAPI + SSE production API)

## Goal

When a reference is too ambiguous to act on, the agent **asks instead of
guessing** — and skips the LLM and all tools for that turn. This is the
"I see two failing pods: redis-abc and cache-def — which one?" behavior from
the architecture, validated on math results.

## What changed (small, by design)

| Component | File | Change |
|-----------|------|--------|
| `resolve_references` | `app/agent/nodes/resolve_references.py` | sets `status="clarifying"` when confidence < `RESOLUTION_CONFIDENCE_THRESHOLD` (0.6) |
| Graph routing | `app/agent/graph.py` | new conditional edge: `resolve_references` → `format_answer` (clarify) or `select_tools` (proceed); `format_answer` now lives in **both** modes |
| `format_answer` | `app/agent/nodes/format_answer.py` | clarification branch: builds the disambiguation question from `resolution_hints` |

No new state fields, no new dependencies, no schema bump.

## Behavior

| Situation | Confidence | Result |
|-----------|-----------|--------|
| "add 1 to the other result" (two candidates) | 0.5 | "You could mean: result 8 (from turn 1); result 6 (from turn 2). Which one should I use?" |
| "subtract 2 from that" on a fresh thread | 0.3 | "…I don't have a matching one in this session's memory. Could you repeat the specific value…" |
| "subtract 2 from that" with memory | 0.9 | proceeds normally (no clarification) |
| User answers "the first one" next turn | 0.9 | resolves via `ordinal_first` and completes the original request |

Key properties, all test-enforced:

- **Zero LLM calls on a clarification turn** — the route bypasses
  `select_tools`/`agent_think` entirely (cost + latency win, and no
  hallucinated guesses).
- **Session memory untouched** — no evidence, no fact extraction; the
  candidates stay exactly as they were for the follow-up turn.
- The clarification question is stored as the assistant message, so the
  user's reply ("the first one") has conversational context.
- Works in deterministic (no-key) mode too — routing lives in the shared graph.

## Out of scope

- SSE `clarification` event type (Phase 6 — the API will tag these turns).
- LLM-generated clarification wording — rules-built from hints, deterministic.
- OCP entities (Phase 7 — same path, pod candidates instead of results).

## Run it

```powershell
docker compose up -d --build
# UI badge: "Phase 5 — LLM: gpt-4o-mini + memory + clarification"
```
