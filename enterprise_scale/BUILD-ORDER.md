# Enterprise Scale Build Order

Build these phases in order. Each phase must pass before moving to the next.

## Phase E0 — Scale contracts & summary API (foundation)

- `AppListItem` + `GET /api/apps/flows?view=summary`
- `GET /api/apps/flows/app` for full detail from cache
- Full path unchanged when `view` omitted / `full`

## Phase E1 — Compact table + investigation drawer

- View switcher: Cards | Compact
- Table columns: App | Type | Status | Failing hop | Top reason | Actions
- Investigate opens drawer; detail fetch + hops/triage/agentic/Approve

## Phase E2 — Load-path hardening for 100+

- Prod cache TTL guidance (`DASHBOARD_SCAN_INTERVAL_SEC > 0`)
- Skip heavy enrichment for healthy apps on summary/light path
- Cache hit + enrichment-skip tests; budget note for 100-app lists

## Phase E3 — Degraded / Critical health precision

- Explicit `degraded` status from metrics/restarts
- Fold `app_metrics` into status after hops

## Phase E4 — Namespace root-cause evaluator + banner

- Evaluator over `namespace_platform`; top banner for quota storms

## Phase E5 — Evidence pack depth

- Tighter warning-event / stack snippets in triage + agentic pack

## Phase E6 — Recent Changes badge

- Image-diff / restartedAt / optional GitOps annotations

## Phase E7 — Approval execution or clear handoff

- Flagged execute-after-approve for allowlisted mutations; else Copy/chat seed

## Phase UI1 — Theme tokens + Systemic Alert Banner

- Slate dark tokens; rose/amber platform alert with Run Platform Triage

## Phase UI2 — Project Quotas metric cards

- Quota card grid with gradient bars and hot borders

## Phase UI3 — High-density workload table

- Status badges, SVG actions, Resource Footprint on compact table

## Phase UI4 — Investigation drawer motion

- Slide-in drawer + visual polish

## Phase UI5 — Card view alignment

- Cards/filters match the slate system
