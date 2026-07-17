# D07 — Rollback plan

| Change | Rollback |
|--------|----------|
| Aggressive scoping | Feature flag `DIAGNOSTIC_STRICT_SCOPE=false` |
| New causes mis-fire | Disable cause ids via catalog allowlist env |
| Full mode issues | mode → `gather` |

Keep D01–D05 types stable; catalog is append-only where possible.
