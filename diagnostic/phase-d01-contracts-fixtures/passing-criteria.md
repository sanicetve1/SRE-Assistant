# D01 — Passing criteria

- [x] `app/diagnostic/types.py` defines Snapshot + Diagnosis with `schema_version`
- [x] `HopId` order documented and enforced as a tuple constant
- [x] `DIAGNOSTIC_ENGINE_MODE` defaults to `off`; invalid value → `off`
- [x] ≥ 6 Tier-1 fixtures present and schema-valid
- [x] `pytest tests/diagnostic/d01` passes
- [x] Full regression suite unchanged (no graph imports of diagnostic yet)
- [x] README links from `diagnostic/BUILD-ORDER.md` still accurate
