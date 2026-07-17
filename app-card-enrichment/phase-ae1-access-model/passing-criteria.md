# AE1 — Passing criteria

- [ ] `app/schemas/app_resources.py` defines all enrichment types; imports cleanly.
- [ ] `AppFlowReport.enrichment` defaults to `None` and round-trips via `model_dump()`.
- [ ] `APP_CARD_ENRICHMENT` config attribute exists and is a `bool`; unset env → `False`.
- [ ] `guarded_call()` classifies: success → `("ok", data)`, `AccessDeniedError` → `rbac_denied`, `ClusterUnavailableError`/other → `unavailable`.
- [ ] `guarded_call()` on a missing client method (None) → `unavailable`, never raises.
- [ ] Full suite green; no existing test changes required.
