# Phase 13 — Rollback plan

| Change | Rollback |
|--------|----------|
| `app/schemas/apps.py` evidence/commands fields | revert to Phase 12 hop shape |
| `app/scanner/oc_commands.py` | delete |
| `app/scanner/hop_evidence.py` | delete |
| `app/scanner/app_flows.py` evidence/events/filter | revert Phase 12 scanner |
| `app/web/server.py` filter query param | remove param |
| `app/web/static/index.html` expand/filter/copy | revert Phase 12 app cards |
| `tests/phase13/` | delete |
| `phases/phase-13-dashboard-evidence/` | delete |

Phase 12 app flow cards continue to work without evidence expansion.
