# Phase 12 — Health dashboard

> **Depends on:** Phase 11 (suggested commands) — investigation chat complete
> **Unlocks:** Agent Phase 13 (approval + remediation)

## Goal

Surface **aggregated cluster health** on a dashboard (pass/warn/fail/no_access)
using direct Kubernetes API access — separate from MCP investigation tools.

## In scope

| Component | File | Notes |
|-----------|------|-------|
| Connection layer | `app/connection/` | external kubeconfig or token; in-cluster mode |
| Health scanner | `app/scanner/health.py` | platform + namespace checks |
| Schemas | `app/schemas/health.py` | `HealthReport`, `ConnectionStatus` |
| API | `app/web/server.py` | `/api/health`, `/api/connection/status` |
| Dashboard UI | `app/web/static/index.html` | cards, 60s refresh, chat drill-down |
| Tests | `tests/phase12/` | TC-130–TC-137 |

## Check outcomes

| Status | Meaning |
|--------|---------|
| `pass` | Check succeeded, healthy |
| `warn` | Warning events or upgrade in progress |
| `fail` | Failing pods, degraded operators, replica mismatch |
| `no_access` | RBAC denied (403) — shown as grey card |
| `unavailable` | Cluster unreachable or misconfigured |

## Gate demo

1. Open **Dashboard** tab
2. See `sanicetve1-dev:pods` **fail** (`test-imagepull`)
3. See platform checks **no access** on Developer Sandbox RBAC
4. Click failing card → switches to **Chat** with investigate prompt pre-filled

## Tests

```powershell
.\.venv\Scripts\python -m pytest tests -q
```
