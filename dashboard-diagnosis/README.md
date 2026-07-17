# Dashboard-first Diagnosis Track

> **Status:** DD1–DD4 built and tested (2026-07-17) — 252 tests green
> **Depends on:** Diagnostic Engine track D01–D07 (PASSED) + working dashboard (`AppFlowScanner`)
> **Does not replace:** The chat agent — it becomes a **support layer** that elaborates the diagnosis the dashboard already computed
> **Related:** [BUILD-ORDER.md](BUILD-ORDER.md) · diagnostic [README.md](../diagnostic/README.md)

## Why this track exists

Today the diagnostic engine (`diagnose()`) only runs inside the **chat graph**. The dashboard shows raw hop status per app, and the ops user must click **Investigate** and go to chat to learn the root cause.

This track moves the deterministic diagnosis onto the **dashboard scan** so every failing app card shows, on launch:

- a clear **root cause** + confidence,
- the **step-by-step hop trace** (where it broke), and
- a concrete **remediation plan** (operator actions).

Chat is then only needed when the ops user wants deeper, interactive help — and it starts from the diagnosis the dashboard already produced.

```text
AppFlowScanner (direct API)
    → build_scan_snapshot() (rich: pods + symptoms + events)
    → diagnose() (pure engine, deterministic)
    → AppFlowReport.diagnosis (typed verdict + plan)
    → App card (verdict + hop trace + plan)
    → Chat (LLM elaborates the same diagnosis — support only)
```

## Design decisions (locked)

| Decision | Choice |
|----------|--------|
| Evidence source for dashboard | **Direct API only** (the scanner already fetches a superset of the engine probes). MCP stays in chat. |
| LLM on the dashboard | **Deterministic first; LLM only as a cached fallback** for `inconclusive` apps. Never per-app on every open. |
| Cadence | Scheduled background scan, default **every 8h (3x/day)**, configurable; plus manual "Run check now". |
| Safety | Every step gated behind a config flag defaulting to **off**. |

## Non-breaking build principle

Each phase ships behind a flag; default behavior is unchanged until we explicitly enable it.

| Flag | Default | Effect when on |
|------|---------|----------------|
| `DASHBOARD_DIAGNOSIS` | `false` | Scanner attaches `diagnosis` to each `AppFlowReport` |
| `DASHBOARD_SCAN_INTERVAL_SEC` | `0` (off) | Background scheduled scan + cache |
| `DASHBOARD_LLM_FALLBACK` | `false` | Bounded LLM assist for `inconclusive` apps in background scan |

Rollback = turn the flag off. No code revert needed for ops safety.

## Phase map (summary)

| Phase | Name | Breaks prod? | Gate |
|-------|------|--------------|------|
| [DD1](phase-dd1-scan-diagnose/) | Diagnose at scan time (backend) | No (flag off) | Fixtures → expected `root_cause` via scanner snapshot |
| [DD2](phase-dd2-card-report/) | Card report (frontend) | No (renders only when `diagnosis` present) | Verdict + trace + plan visible on cards |
| [DD3](phase-dd3-cache-scheduler/) | Cache + scheduled scan | No (interval 0 = off) | Cached report served instantly; manual trigger works |
| [DD4](phase-dd4-llm-fallback/) | LLM fallback for inconclusive | No (flag off) | `inconclusive` apps get bounded LLM narrative, cached |

## What we reuse (do not rewrite)

| Existing asset | Role in this track |
|----------------|--------------------|
| `diagnose()` (`app/diagnostic/engine.py`) | Pure verdict engine, called at scan time |
| `AppFlowScanner` (`app/scanner/app_flows.py`) | Direct-API sensor; already fetches pods/events/workload |
| Tier-1 fixtures (`tests/diagnostic/fixtures/`) | Regression corpus for scanner-built snapshots |
| `build_llm()` (`app/agent/llm.py`) | LLM client for the DD4 fallback |
| Investigate button + chat seed | Hand-off point to the support chat |

## Folder layout

```text
dashboard-diagnosis/
  README.md                 ← this file
  BUILD-ORDER.md            ← dependencies + gates
  phase-dd1-scan-diagnose/
  phase-dd2-card-report/
  phase-dd3-cache-scheduler/
  phase-dd4-llm-fallback/
```
