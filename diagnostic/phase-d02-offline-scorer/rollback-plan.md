# D02 — Rollback plan

| Change | Rollback |
|--------|----------|
| Scorer / catalog / engine | Revert `app/diagnostic/` to D01-only types+stubs |
| Tests | Remove `tests/diagnostic/d02` |

**Risk:** None to runtime — unused by graph.
