# Phase DD1 — Diagnose at scan time (backend)

> **Status:** in progress
> **Depends on:** Diagnostic engine D01–D07 (PASSED)
> **Unlocks:** DD2 card report
> **Flag:** `DASHBOARD_DIAGNOSIS` (default `false`) — zero runtime change when off

## Goal

Run the deterministic engine during the dashboard scan and attach a typed `diagnosis` to each `AppFlowReport`, using **direct-API data only**. No frontend, no cache, no LLM.

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| DD1.1 | Schema field | `app/schemas/apps.py` | `diagnosis: dict \| None = None` on `AppFlowReport` |
| DD1.2 | Rich snapshot mapper | `app/diagnostic/snapshot.py` | `build_scan_snapshot(...)` — pods+symptoms+events+workload → `InvestigationSnapshot` |
| DD1.3 | Config flag | `app/config.py`, `.env.example` | `DASHBOARD_DIAGNOSIS` default `false` |
| DD1.4 | Scanner wiring | `app/scanner/app_flows.py` | `_build_app` calls `diagnose()` when flag on; attaches `diagnosis` |

## Why a new snapshot builder (DD1.2)

The existing `_investigate_seed` → `snapshot_from_app_flow` path is intentionally **shallow** (pod names only). For the dashboard verdict to be useful we need pod phase/ready/symptoms and events, which the scanner already parses (`_pod_status_label`, `app_events`). `build_scan_snapshot()` is a pure function so it is unit-testable against the Tier-1 fixtures and reusable later.

## Out of scope

- Any frontend change (DD2)
- Caching / scheduling (DD3)
- LLM (DD4)
- Changing `snapshot_from_app_flow` or the chat path

## Modular boundaries

- `build_scan_snapshot()` is pure: inputs are already-parsed dicts/objects, output is `InvestigationSnapshot`.
- Scanner imports `diagnose` lazily and only executes it behind the flag.
- When `DASHBOARD_DIAGNOSIS=false`, `AppFlowReport.diagnosis` stays `None` and the report is byte-identical to today.

## Gate demo

1. `pytest tests/dashboard_diagnosis/dd1` green.
2. With flag on, each Tier-1 fixture-shaped app yields the expected `root_cause`.
3. With flag off, existing `tests/**` app-flow tests unchanged.
4. `/api/apps/flows` response contains `diagnosis` when flag on.

## Tests

`tests/dashboard_diagnosis/dd1/` — TC-DD1-01+
