# Phase 12 — Rollback plan

| Change | Rollback |
|--------|----------|
| `app/connection/` | delete package |
| `app/scanner/` | delete package |
| `app/schemas/health.py` | delete |
| `app/config.py` connection vars | remove Phase 12 block |
| `app/web/server.py` health endpoints | remove routes + lifespan |
| `app/web/static/index.html` dashboard | revert to chat-only UI |
| `docker-compose.yml` kubeconfig mount | remove volume + env |
| `requirements.txt` kubernetes | remove if unused |
| `tests/phase12/` | delete |
| `phases/phase-12-dashboard/` | delete |

Chat-only mode works without connection layer if `GET /api/health` is not called.
