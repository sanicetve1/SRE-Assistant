# E3 — Degraded / Critical health precision

## Scope

Elevate healthy-looking apps to `degraded` when metrics/restarts show stress.

## Rules

- CPU or Mem pct > 90 → `degraded` (only from `pass`)
- Container restart count > 3 → `degraded`
- CrashLoop / 0 ready / route 5xx remain `fail`/`warn` via hops

## Tests

- `TC-E3-01`: high CPU metrics → overall `degraded`
- `TC-E3-02`: many restarts → `degraded`
- `TC-E3-03`: fail hops stay `fail` (not downgraded)
