# D01 — Rollback plan

| Change | Rollback |
|--------|----------|
| New `app/diagnostic/` package | Delete package; remove tests; no runtime callers yet |
| Env var `DIAGNOSTIC_ENGINE_MODE` | Unset; code treats missing as `off` |
| Fixture files | Delete `tests/diagnostic/fixtures/` |

**Risk:** Negligible — no production path depends on D01.
