# E1 — Compact table + investigation drawer

## Scope

Add a dense table view that loads summary data and opens an investigation drawer for detail.

## Implementation Tasks

1. View switcher: Cards | Compact near app filters.
2. Compact table: App | Type | Status | Failing hop | Top reason | Actions.
3. Compact list fetch uses `?view=summary`; Cards keep full flows.
4. Investigate opens drawer; fetch `GET /api/apps/flows/app`; render hops, triage, agentic, Approve/Reject, Open in chat.
5. Persist view preference in `localStorage`.

## Pass Criteria

- 100 summary rows render without per-row enrichment DOM.
- Investigate opens drawer from summary + detail fetch.
- Card view behavior unchanged when Cards is selected.

## Real Test Cases

- `TC-E1-01`: Frontend markers for view switcher, `#appCompactTable`, drawer container.
- `TC-E1-02`: Compact path references `view=summary` and `/api/apps/flows/app`.
- `TC-E1-03`: No enrichment section markers inside compact table row markup.

## Rollback

- Select Cards view (or clear `localStorage` preference); compact unused.
