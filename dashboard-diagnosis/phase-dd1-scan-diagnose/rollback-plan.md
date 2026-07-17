# DD1 — Rollback plan

| Change | Rollback |
|--------|----------|
| `diagnosis` field on `AppFlowReport` | Additive optional field; leave in place (ignored) or remove if unused |
| `build_scan_snapshot()` in `snapshot.py` | Pure helper with no other callers; delete function |
| `DASHBOARD_DIAGNOSIS` env flag | Set `false` (default) — scanner skips `diagnose()` entirely |
| Scanner wiring in `_build_app` | Guarded by flag; off = original code path |

**Risk:** Negligible — with `DASHBOARD_DIAGNOSIS=false` the report is byte-identical to today and no diagnostic code runs in the scan path.
