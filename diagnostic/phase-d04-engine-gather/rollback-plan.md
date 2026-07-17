# D04 — Rollback plan

| Change | Rollback |
|--------|----------|
| Engine gather | `DIAGNOSTIC_ENGINE_MODE=shadow` or `off` |
| investigation.py | Feature-flag branch removes engine path |

**Preferred ops rollback:** mode `shadow` (keep observability) or `off`.
