# Phase D04 — Engine-controlled gather

> **Depends on:** D03  
> **Unlocks:** D05 verdict binding  
> **Mode:** `gather` (opt-in) — steers **tools only**; LLM still free-writes the report

## Goal

When Diagnosis `status=needs_probe`, the graph **must** queue `next_probe` (engine wins over early LLM final answers). This replaces the shallow playbook force-gather as the primary depth mechanism for investigate turns.

## In scope

| Component | Change |
|-----------|--------|
| `investigation.py` | Delegate to `ProbePlanner` when mode ∈ {`gather`,`full`} |
| `agent_think` | Keep existing force hook; engine path preferred |
| Snapshot refresh | After each `run_tools`, rebuild Snapshot → re-diagnose |
| Caps | Respect `MAX_TOOL_ITERATIONS`; max N engine probes per turn (e.g. 5) |
| Playbook force | Fallback when mode `off`/`shadow` or diagnose inconclusive without probe |

## Behavior matrix

| Mode | LLM requests tools | Engine needs_probe | Result |
|------|--------------------|--------------------|--------|
| `off`/`shadow` | Yes | Ignored for routing | Today’s force-gather |
| `gather`/`full` | Yes | Yes | Union or engine-first; never answer until probe done or cap |
| `gather`/`full` | No (final text) | Yes | **Defer answer**, run next_probe |
| `gather`/`full` | No | No (complete) | Allow answer |

## Out of scope

- Overwriting LLM Finding with machine summary (D05)
- Changing suggestion builder (D05)
- Dashboard hop seed quality (D06) — question regex + evidence only is OK

## Gate demo

1. Investigate empty-pods app with mode `gather` → at least events + workload/resources probe before answer  
2. Mode `off` → prior behavior preserved  
3. No infinite loop when probe fails (attempt counted)

## Tests

`tests/diagnostic/d04/` — force probe when LLM answers early; cap; fallback
