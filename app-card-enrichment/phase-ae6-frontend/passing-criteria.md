# AE6 — Passing criteria

- [ ] `/` served HTML contains `renderCardEnrichment`, `card-enrichment`, `cap-fill`, `enr-chip`.
- [ ] Card renders only when `enrichment` present (flag off = unchanged).
- [ ] Warn bar color thresholds (ok <70, warn <90, crit ≥90).
- [ ] Access states render as "Access denied (RBAC)" / "Metrics unavailable" / "Not used".
- [ ] Clicks inside `.card-enrichment` do not start an investigation.
- [ ] `APP_CARD_ENRICHMENT=true` in `.env`; image rebuilt; container recreated.
- [ ] Full suite green.
