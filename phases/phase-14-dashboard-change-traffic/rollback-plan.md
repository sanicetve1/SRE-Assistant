# Phase 14 — Rollback plan

| Change | Rollback |
|--------|----------|
| `app/scanner/route_probe.py` | delete |
| `change_context` / `traffic` hop in schemas | remove fields |
| `app/scanner/app_flows.py` probe + workload context | revert Phase 13 |
| `app/config.py` `DASHBOARD_PROBE_ROUTES` | remove |
| UI traffic hop + change banner | revert Phase 13 UI |
| `tests/phase14/` | delete |

Phase 13 evidence layer remains functional without probes.
