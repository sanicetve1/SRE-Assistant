# D03 — Rollback plan

| Change | Rollback |
|--------|----------|
| State field `diagnosis` | Stop writing it; ignore in clients (UI may not show yet) |
| format_answer / think hook | Guard with mode=`off` or remove call |
| Env | `DIAGNOSTIC_ENGINE_MODE=off` |

**Ops rollback:** set mode `off` — immediate, no redeploy of logic required if flag is env-based.
