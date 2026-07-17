# AE4 — Rollback plan

- **Runtime:** `APP_CARD_ENRICHMENT=false` → no inventory reads happen.
- **Partial:** each list read is guarded; a denied/unavailable read only sets the group's state and never breaks the scan.
- **Full revert:** delete `app/scanner/enrichment/references.py` and `resources.py`, remove the four `list_*` methods from `OCPClient` + fake client, and revert the `ctx.reads` additions in `context.py` and the `resources=` wiring in `builder.py`.
