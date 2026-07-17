# Phase D02 — Offline hop / cause scorer

> **Status:** PASSED (2026-07-16)  
> **Depends on:** D01  
> **Unlocks:** D03 shadow mode  
> **Mode impact:** none — still **no graph wiring**

## Goal

Implement the **deterministic brain** as pure functions:  
`diagnose(snapshot) → Diagnosis` with skip, score, next_probe, and walk-back — proven only on fixtures.

## In scope

| Component | Path | Notes |
|-----------|------|-------|
| Hop walker | `app/diagnostic/walker.py` | First failing/unknown hop; skip `ok` |
| Cause catalog v1 | `app/diagnostic/catalog/causes_v1.py` | Tier-1 CauseIds (≥ 8) |
| Scorer | `app/diagnostic/scorer.py` | Rank / kill causes for active hop |
| Planner | `app/diagnostic/planner.py` | Emit `next_probe` when ambiguous |
| Facade | `app/diagnostic/engine.py` | `diagnose()` entrypoint |

## Tier-1 CauseIds (minimum)

| CauseId | Hop | Signal |
|---------|-----|--------|
| `scaled_to_zero` | workload | desired == 0 |
| `no_pods` | pods | count == 0 (desired > 0 or unknown) |
| `config_key_missing` | container | CreateContainerConfigError / missing key event |
| `image_pull` | container | ImagePullBackOff / ErrImagePull |
| `crash_loop` | container | CrashLoopBackOff |
| `readiness_failing` | container/endpoints | Running not Ready + probe events |
| `traffic_http_error` | traffic | HTTP probe warn/fail |
| `selector_mismatch` | endpoints | pods exist, not selected |
| `healthy` | — | all required hops ok |

## Extensibility rule

New causes = new catalog entry + fixture + assert in `tests/diagnostic/d02`. No changes to walker order unless version bump.

## Out of scope

- Live MCP calls
- Graph integration
- Suggestion binding

## Gate demo

Run offline:

```text
diagnose(flow-broken-config)     → config_key_missing
diagnose(flow-degraded-scaled-zero) → scaled_to_zero, actions use sts/
diagnose(flow-healthy)           → healthy / null failing_hop
```

## Tests

`tests/diagnostic/d02/` — one test per Tier-1 fixture + skip/rerun unit tests
