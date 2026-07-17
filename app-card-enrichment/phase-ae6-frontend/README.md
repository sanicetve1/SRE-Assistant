# Phase AE6 — Frontend render + enable + UI checkpoint

> **Status:** PASSED (2026-07-17)
> **Depends on:** AE2–AE5 (produces the `enrichment` payload)
> **Flag:** `APP_CARD_ENRICHMENT` — enabled here for UI testing

## Goal

Render the `enrichment` payload on each app card: rollout line, app capacity warn
bars (used/allocated), per-pod rows (usage % + restarts/OOM), resource inventory
chips (with `Not used` / `Access denied (RBAC)` / `Metrics unavailable`), node
conditions, and a recent-events timeline. Renders only when `enrichment` present,
so cards are unchanged when the flag is off.

## Steps

| Step | Component | Target path | Notes |
|------|-----------|-------------|-------|
| AE6.1 | CSS + JS | `app/web/static/index.html` | `renderCardEnrichment()`, warn bars, chips; ignore clicks inside `.card-enrichment` |
| AE6.2 | Enable + rebuild | `.env`, Docker image | `APP_CARD_ENRICHMENT=true`; rebuild `ocp-agent:phase7`; UI checkpoint |

## Gate demo

1. `pytest tests/app_card_enrichment/ae6` green (served-HTML markers).
2. Full suite green.
3. Image rebuilt; `/` serves `renderCardEnrichment` + `card-enrichment`.
4. Manual: app card shows capacity bars, pod rows, resource chips, node + events.
