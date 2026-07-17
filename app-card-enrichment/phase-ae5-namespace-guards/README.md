# Phase AE5 — Namespace guards + node conditions + events timeline

> **Status:** PASSED (2026-07-17)
> **Depends on:** AE1 access model + AE3 context
> **Unlocks:** AE6 (renders these sections)
> **Flag:** `APP_CARD_ENRICHMENT` (default `false`)

## Goal

Round out the card's OCP coverage:

- **ResourceQuota / LimitRange** — namespace guards that constrain the app (shown per namespace; `not_used` when none).
- **Node conditions** — for the nodes hosting the app's pods (Ready + pressure). Cluster-scoped, so `rbac_denied` for locked-down users.
- **Events timeline** — recent events for the app, newest first.

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| AE5.1 | Client reads | `app/connection/client.py` | `list_resource_quotas`, `list_limit_ranges` (nodes reuse existing `list_nodes`) |
| AE5.2 | Builders | `app/scanner/enrichment/namespace_guards.py` | quota/limitrange groups, `build_node_conditions`, `build_events` |
| AE5.3 | Context + builder | `context.py`, `builder.py` | fetch quotas/limitranges/nodes once; set `nodes`, `nodes_state`, `events` + append quota/limitrange groups |

## Access states

- ResourceQuota / LimitRange: `ok` (+items) / `not_used` / `rbac_denied` / `unavailable`.
- Nodes: `AppEnrichment.nodes_state` = `ok` / `rbac_denied` / `unavailable` (namespaced users usually can't read nodes).

## Out of scope

- Frontend (AE6).

## Gate demo

1. `pytest tests/app_card_enrichment/ae5` green.
2. Quota/LimitRange listed or `not_used`.
3. Node conditions built for the app's nodes; denied nodes → `nodes_state=rbac_denied`, empty list.
4. Events timeline sorted newest-first and capped.
