# E6 — Recent Changes badge

## Scope

Extend `change_context` with image diff, `restarted_at`, optional GitOps source, and `recent_change` within 24h.

## Tests

- `TC-E6-01`: previous-image annotation → `image_changed` + recent badge
- `TC-E6-02`: missing GitOps metadata stays silent
