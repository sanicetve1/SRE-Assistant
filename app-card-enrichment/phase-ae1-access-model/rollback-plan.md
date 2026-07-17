# AE1 — Rollback plan

AE1 is additive and inert (no runtime path touches it yet).

- **Runtime:** nothing to roll back — `APP_CARD_ENRICHMENT` defaults `false`; `enrichment` stays `None`.
- **Full revert:** delete `app/schemas/app_resources.py`, `app/scanner/enrichment/`, remove the `enrichment` field from `AppFlowReport`, and the `APP_CARD_ENRICHMENT` block from `config.py` + `.env.example`.
- No data migration; no persisted state.
