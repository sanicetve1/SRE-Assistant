# AE5 — Rollback plan

- **Runtime:** `APP_CARD_ENRICHMENT=false` → no AE5 reads happen.
- **Partial:** all reads guarded; denied/absent only set access states.
- **Full revert:** delete `app/scanner/enrichment/namespace_guards.py`, remove `list_resource_quotas`/`list_limit_ranges` from client + fake, remove the `nodes_state` field + AE5 wiring in `context.py`/`builder.py`.
