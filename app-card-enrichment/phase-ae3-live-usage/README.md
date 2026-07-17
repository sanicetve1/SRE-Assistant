# Phase AE3 — Live usage (metrics.k8s.io) + warn bars

> **Status:** PASSED (2026-07-17)
> **Depends on:** AE2 (containers to merge usage into) + AE1 access model
> **Unlocks:** AE6 warn bars (used vs allocated)
> **Flag:** `APP_CARD_ENRICHMENT` (default `false`)

## Goal

Add the **"used"** side of the capacity bar: live CPU/memory usage from
`metrics.k8s.io/v1beta1`, merged into each container, plus usage-vs-allocated
percentages and an **app-level aggregate**. Handle a locked-down or
metrics-less cluster gracefully.

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| AE3.1 | Client read | `app/connection/client.py` | `list_pod_metrics(ns)` → metrics.k8s.io pods; 401/403 → `AccessDeniedError`, other → `ClusterUnavailableError` |
| AE3.1 | Fake client | `tests/phase12/fake_cluster.py` | `list_pod_metrics` + `deny_metrics` / `no_metrics` toggles |
| AE3.2 | Quantity parsing | `app/scanner/enrichment/usage.py` | `parse_cpu_millicores`, `parse_mem_bytes`, `compute_pct` |
| AE3.2 | Merge + aggregate | `app/scanner/enrichment/usage.py` | `merge_usage(pods, ctx)`, `build_app_metrics(pods, ctx)` |
| AE3.3 | Context + builder | `context.py`, `builder.py` | fetch metrics once per namespace; set `metrics_state` |

## Access-state mapping (metrics)

| metrics read outcome | pod/app `metrics_state` | UI |
|----------------------|-------------------------|----|
| success | `ok` | usage % + warn bar |
| 401/403 | `rbac_denied` | "Access denied (RBAC)" |
| 404/503/absent/other | `no_metrics` | "Metrics unavailable" |

Warn-bar percent = usage ÷ **limit** (fallback **request**). When neither is set,
percent is `None` (bar shows "no limit set").

## Unit handling

- CPU: `n` (nano), `u` (micro), `m` (milli), or cores → normalized to **millicores**.
- Memory: `Ki/Mi/Gi/Ti/Pi/Ei` (binary) and `K/M/G/...` (decimal) and plain bytes → **bytes**.

## Out of scope

- Resource inventory (AE4), namespace guards (AE5), frontend (AE6).

## Gate demo

1. `pytest tests/app_card_enrichment/ae3` green.
2. Usage merges into containers; `cpu_pct`/`mem_pct` computed against limits.
3. App aggregate sums usage + limits.
4. `deny_metrics` → `rbac_denied`; `no_metrics` → `no_metrics`; neither crashes the scan.
