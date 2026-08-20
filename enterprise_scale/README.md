# Enterprise SRE Scale Plan

Phased rollout to make the dashboard usable at **100+ apps** without shipping/rendering full enrichment for every card.

## Goal

- Serve a **summary-first** app list for dense namespaces.
- Lazy-load full card/drawer detail on Investigate.
- Keep healthy-app scans cheap; enrich fail/warn (and drawer/refresh) fully.
- Preserve the existing full `/api/apps/flows` path for Card View.

## What we reuse

- Cache-first scan: `app/scanner/app_flows_cache.py`, `app/web/server.py`
- Deterministic diagnosis + hops on `AppFlowReport`
- Startup triage, namespace capacity, agentic drawer evidence (on demand)
- **React SPA** (summary-first + virtualized table): see [REACT-MIGRATION-BUILD-ORDER.md](./REACT-MIGRATION-BUILD-ORDER.md)

## Feature surface

| Phase | Focus |
|-------|--------|
| E0 | Summary API + detail GET |
| E1 | Compact table + investigation drawer |
| E2 | Cache/enrichment hardening for 100+ |
| E3+ | Degraded status, ns banner, evidence depth, GitOps badge, approve-execute (later) |

## Build strategy

Implement under `enterprise_scale/phases/` with scope, tasks, pass criteria, tests, rollback.
Use `enterprise_scale/BUILD-ORDER.md` for sequence.
