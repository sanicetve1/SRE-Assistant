# Phase AE1 — Access model + schemas + flag

> **Status:** PASSED (2026-07-17)
> **Depends on:** connection layer errors (`AccessDeniedError`, `ClusterUnavailableError`)
> **Unlocks:** AE2 (producers fill these schemas)
> **Flag:** `APP_CARD_ENRICHMENT` (default `false`)

## Goal

Define the **contracts** for everything the enrichment track produces, plus a single **access classifier** so every read degrades to a clear state (`ok` / `rbac_denied` / `unavailable` / `not_used` / `no_metrics`). No cluster reads, no scanner wiring, no frontend.

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| AE1.1 | Schemas | `app/schemas/app_resources.py` | `AccessState`, `ResourceRef`, `ResourceGroup`, `ContainerResources`, `PodMetrics`, `AppMetrics`, `RolloutInfo`, `NodeCondition`, `EventEntry`, `AppEnrichment` |
| AE1.2 | Report field | `app/schemas/apps.py` | `enrichment: AppEnrichment \| None = None` on `AppFlowReport` |
| AE1.3 | Config flag | `app/config.py`, `.env.example` | `APP_CARD_ENRICHMENT` default `false` |
| AE1.4 | Access classifier | `app/scanner/enrichment/access.py` | `guarded_call(fn)` → `(data, AccessState)`; maps exceptions + missing method |

## Access states

| State | Meaning | UI label |
|-------|---------|----------|
| `ok` | Read succeeded, data present | value + warn bar |
| `rbac_denied` | 401/403 (RBAC) | "Access denied (RBAC)" |
| `unavailable` | API unreachable / other error / method missing | "Unavailable" |
| `not_used` | Resource type not referenced by this app | "Not used" |
| `no_metrics` | metrics.k8s.io absent (404/503) | "Metrics unavailable" |

## Out of scope

- Any cluster read or scanner change (AE2+)
- Any frontend (AE6)

## Gate demo

1. `pytest tests/app_card_enrichment/ae1` green.
2. Schemas round-trip via `model_dump()`.
3. `guarded_call` returns `rbac_denied` for `AccessDeniedError`, `unavailable` for `ClusterUnavailableError`/missing method, `ok` otherwise.
4. `APP_CARD_ENRICHMENT` parses to `False` when unset.
