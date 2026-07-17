# AE2 — Rollback plan

- **Runtime:** `APP_CARD_ENRICHMENT=false` (default) → `_scan_enrichment` returns `None`; report unchanged.
- **Full revert:** delete `app/scanner/enrichment/pod_basics.py`, `rollout.py`, `builder.py`, and remove `_scan_enrichment` + its call/field in `app/scanner/app_flows.py`.
- No persisted state; mappers are pure.
