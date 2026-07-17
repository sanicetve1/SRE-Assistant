# Dashboard-first Diagnosis — Build Order

```mermaid
flowchart LR
  DD1[DD1 Scan diagnose]
  DD2[DD2 Card report]
  DD3[DD3 Cache + scheduler]
  DD4[DD4 LLM fallback]

  DD1 --> DD2 --> DD3 --> DD4
```

Each phase is split into small, independently testable steps. Run `pytest` after every step.

## Step breakdown

| Step | Change | Flag / risk |
|------|--------|-------------|
| DD1.1 | `diagnosis` field on `AppFlowReport` schema | Additive, default `None` |
| DD1.2 | Pure `build_scan_snapshot()` rich mapper | Library only, no callers |
| DD1.3 | `DASHBOARD_DIAGNOSIS` flag (default off) | Config only |
| DD1.4 | Wire scanner to run `diagnose()` when flag on | Gated; off = identical report |
| DD2.1 | Render verdict line + hop trace on cards | Renders only when `diagnosis` present |
| DD2.2 | Render remediation plan (copy buttons) | Frontend only |
| DD2.3 | `needs_probe`/`inconclusive` CTA + chat seed hand-off | Frontend only |
| DD2.4 | Rebuild image + UI checkpoint | No code |
| DD3.1 | In-memory cache + single-flight lock | Endpoint reads cache; `?refresh=true` bypass |
| DD3.2 | Background scheduled scan in `lifespan` | Interval `0` = disabled |
| DD3.3 | Manual scan endpoint + button + timestamps | Additive endpoint |
| DD4.1 | Bounded LLM fallback for `inconclusive` | Flag off default; capped + timeout |
| DD4.2 | Frontend LLM-derived badge | Frontend only |

## Dependency rules

1. **Backend before frontend**: DD1 must produce a correct `diagnosis` before DD2 renders it.
2. **On-demand before cache**: DD1/DD2 run per request; DD3 adds caching without changing the report shape.
3. **Deterministic before LLM**: DD4 only touches apps the engine returns as `inconclusive`.
4. **No API contract break**: `diagnosis` is an additive optional field; existing clients ignore it.

## Phase gates

| Phase | Requires | Gate to proceed | Default after gate |
|-------|----------|-----------------|--------------------|
| **DD1** | D01–D07 engine | Tier-1 fixtures → expected `root_cause` from scanner snapshot; flag off = report unchanged | `DASHBOARD_DIAGNOSIS=false` |
| **DD2** | DD1 | Verdict + trace + plan visible; `needs_probe`/`inconclusive` shows Investigate CTA | frontend shipped |
| **DD3** | DD2 | Cached report served on launch; manual trigger re-scans; unreachable cluster skipped | `DASHBOARD_SCAN_INTERVAL_SEC=0` |
| **DD4** | DD3 | `inconclusive` apps get bounded LLM narrative; cap + timeout enforced | `DASHBOARD_LLM_FALLBACK=false` |

## Risk controls

| Risk | Mitigation |
|------|------------|
| Break existing dashboard | Diagnosis attached only when `DASHBOARD_DIAGNOSIS=true`; off = byte-identical report |
| Slow dashboard load | Deterministic engine is pure/fast; heavy work (LLM) runs in background scan + cache |
| LLM cost blowup | DD4 bounded by max-apps-per-scan + timeout, `inconclusive`-only, cached |
| Cluster unreachable during scheduled scan | Background task skips and keeps last cache |
| MCP dependency creep | Dashboard uses direct API only; MCP unchanged in chat |

## Future enhancements (later)

| ID | Name | Intent |
|----|------|--------|
| DD5 | Per-app history | Track verdict changes across scans |
| DD6 | Notify on new failures | Webhook/Slack when a fresh scan finds a new fail |
| DD7 | Verify loop | Re-scan an app after an operator applies the plan |
