# DD4 — Rollback plan

| Change | Rollback |
|--------|----------|
| LLM fallback module | Set `DASHBOARD_LLM_FALLBACK=false` — never invoked |
| Background scan hook | Guarded by flag; off = deterministic-only scan |
| Frontend LLM badge | Frontend-only; remove badge block |

**Risk:** Low — flag off means no LLM code runs from the dashboard path; DD1–DD3 deterministic behavior is untouched.
