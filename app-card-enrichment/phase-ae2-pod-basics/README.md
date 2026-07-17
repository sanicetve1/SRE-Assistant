# Phase AE2 — Pod requests/limits + restarts/OOM + rollout

> **Status:** PASSED (2026-07-17)
> **Depends on:** AE1 schemas + flag
> **Unlocks:** AE3 (live usage merges into these containers)
> **Flag:** `APP_CARD_ENRICHMENT` (default `false`)

## Goal

Fill the **free** parts of `AppEnrichment` — the data the scanner already fetches (`matched_pods`, `workload`) — with no new cluster reads:

- per-container **requests/limits** (CPU + memory, the "allocated" side of the bar),
- per-container **restarts** and **last terminated reason** (e.g. `OOMKilled (exit 137)`),
- per-pod **phase / ready / node**,
- workload **rollout** status (desired / ready / updated / available).

Live usage (the "used" side) and the app-level aggregate come in AE3.

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| AE2.1 | Pod mapper | `app/scanner/enrichment/pod_basics.py` | `build_pod_metrics(pod)` → `PodMetrics` (handles camelCase + snake_case) |
| AE2.2 | Rollout mapper | `app/scanner/enrichment/rollout.py` | `build_rollout(kind, workload)` → `RolloutInfo` |
| AE2.3 | Builder + wiring | `app/scanner/enrichment/builder.py`, `app/scanner/app_flows.py` | `build_enrichment(...)`; `_scan_enrichment` gated by flag; attach to `AppFlowReport` |

## Key detail — key casing

Pods come from `OCPClient` via `to_dict()` (snake_case: `container_statuses`, `restart_count`, `last_state`, `node_name`) but test/mocks and some paths use camelCase. All mappers read **both** spellings.

## Out of scope

- Live usage / percentages / app aggregate (AE3)
- Resource inventory (AE4), namespace guards (AE5), frontend (AE6)

## Gate demo

1. `pytest tests/app_card_enrichment/ae2` green.
2. Requests/limits/restarts/OOM parsed from a crafted pod (both casings).
3. Rollout status computed for Deployment + StatefulSet.
4. Flag off → `AppFlowReport.enrichment is None` (report unchanged); flag on → `enrichment.pods` populated.
