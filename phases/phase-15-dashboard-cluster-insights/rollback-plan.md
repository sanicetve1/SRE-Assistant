# Phase 15 — Rollback plan

| Change | Rollback |
|--------|----------|
| `app/scanner/cluster_insights.py` | delete |
| `app/schemas/insights.py` | delete |
| `GET /api/cluster/insights` | remove route |
| Cluster tab insight sections in UI | revert to platform cards only |
| `tests/phase15/` | delete |

Phase 13–14 Apps dashboard unaffected.
