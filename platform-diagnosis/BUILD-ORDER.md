# Platform Diagnosis — Build Order

```mermaid
flowchart LR
  PD0[PD0 Contracts]
  PD1[PD1 Medium causes]
  PD2[PD2 Platform scorers]
  PD3[PD3 Two-pass]
  PD4[PD4 Scan wiring]
  IG[IG1-IG4 Ingress correlation]

  PD0 --> PD1 --> PD2 --> PD3 --> PD4 --> IG
```

Each phase is split into small, independently testable steps. Run `pytest` after every step.

## Step breakdown

| Step | Change | Flag / risk |
|------|--------|-------------|
| PD0.1 | `PlatformSnapshot`, `PlatformRollout` types | Additive optional field on snapshot |
| PD0.2 | Pure `build_platform_snapshot()` | Library only |
| PD0.3 | `DIAGNOSTIC_PLATFORM_CAUSES` flag (default off) | Config only |
| PD0.4 | `build_scan_snapshot(platform=…)` param | Off = unchanged |
| PD0.5 | Tier-2 fixtures under `tests/diagnostic/fixtures/pd-*` | Tests only |
| PD1.1 | `rollout_stuck` scorer in `causes_v2` | Gated by flag |
| PD1.2 | Strengthen traffic/readiness/selector in `causes_v1` | Backward-safe |
| PD2.1 | Remaining platform scorers in `causes_v2` | Gated by flag |
| PD3.1 | Platform-pass preference in `scorer.py` | Flag off = Tier-1 only |
| PD4.1 | Scanner passes ctx/route to `_scan_diagnosis` | Requires both flags |

## Phase gates

| Phase | Gate | Default after gate |
|-------|------|--------------------|
| **PD0** | Types round-trip; fixtures parse | `DIAGNOSTIC_PLATFORM_CAUSES=false` |
| **PD1** | `pd-rollout-stuck` → `rollout_stuck` | flag off |
| **PD2** | All `pd-*` fixtures → expected cause | flag off |
| **PD3** | NP beats generic traffic when pods OK | flag off |
| **PD4** | `_scan_diagnosis` attaches platform; full pytest green | ready for live test |

## Risk controls

| Risk | Mitigation |
|------|------------|
| Break Tier-1 diagnosis | Platform scorers not registered when flag off |
| False positives on traffic | PD3 dampens generic HTTP when platform signal is stronger |
| Extra cluster reads | Reuses AE enrichment context; no new API surface |
| Slow scans | Platform build is pure; ctx fetch shared with AE when both on |

## Future (PD5+)

| ID | Name | Intent |
|----|------|--------|
| PD5 | Break app scenarios | Sandbox apps for NP/quota/TLS validation |
| PD6 | SCC-specific cause | OpenShift SCC denial scoring |
| PD7 | LimitRange cause | Pod spec rejected by namespace limits |
