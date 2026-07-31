# E4 — Namespace root-cause banner

## Scope

Evaluate `namespace_platform` quotas/capacity and show a top banner when pressure correlates with failing apps.

## Tests

- `TC-E4-01`: quota pct ≥ 95 with failing apps → banner with affected count
- `TC-E4-02`: no pressure → no banner
