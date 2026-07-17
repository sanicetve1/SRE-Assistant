# Phase AE7 — Collapsible App vs Platform UI sections

> **Status:** PASSED (2026-07-17)
> **Depends on:** AE1–AE6 (enrichment payload on cards)
> **Unlocks:** AE8+ (platform metrics render inside Platform section)
> **Flag:** none (frontend only; `APP_CARD_ENRICHMENT` must be on to see data)

## Goal

Split the enrichment block into two **collapsible** sections inside each app card:

- **App metrics** — rollout, capacity, pods, app resources (CM/Secret/PVC/HPA), recent events
- **Platform context** — ResourceQuota, LimitRange, nodes, and (from AE8+) NetworkPolicy, PDB, Route/TLS, SCC, ServiceAccount

No API/schema change in AE7 — the UI classifies existing `resources` by kind.

## Steps

| Step | Component | Notes |
|------|-----------|-------|
| AE7.1 | CSS | `.enr-collapse`, header chevron, summary chips |
| AE7.2 | JS | `renderCardEnrichment` → app/platform bodies + toggle state |
| AE7.3 | UX | App expanded on fail/warn; Platform expanded when platform degraded |

## Gate

`pytest tests/app_card_enrichment/ae7` green; full suite green; served HTML contains collapse hooks.
