# AE6 — Rollback plan

- **Runtime:** set `APP_CARD_ENRICHMENT=false` and restart → `enrichment` is `None`, cards render exactly as before (the JS renders nothing for a missing payload).
- **Full revert:** remove the AE CSS block, `renderCardEnrichment` / `renderCapRow` / helpers, the `${renderCardEnrichment(app.enrichment)}` call, and the `.card-enrichment` click-ignore line from `index.html`.
