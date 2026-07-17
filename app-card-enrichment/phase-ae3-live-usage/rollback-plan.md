# AE3 — Rollback plan

- **Runtime:** `APP_CARD_ENRICHMENT=false` → no metrics read happens.
- **Partial:** metrics read is best-effort via `guarded_call`; a failing/absent metrics API only sets `metrics_state` and never breaks the scan, so no rollback needed for metrics outages.
- **Full revert:** delete `app/scanner/enrichment/usage.py`, remove `list_pod_metrics` from `OCPClient` + fake client, and revert `context.py`/`builder.py` usage wiring.
