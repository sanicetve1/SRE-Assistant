# AE5 — Passing criteria

- [ ] `list_resource_quotas` / `list_limit_ranges` added to client + fake, typed errors.
- [ ] ResourceQuota group: `ok` with items when present, `not_used` when empty, `rbac_denied` when denied.
- [ ] LimitRange group same states.
- [ ] `build_node_conditions` returns Ready + pressure issues for the app's nodes.
- [ ] Node read denied → `nodes_state=rbac_denied`, empty node list.
- [ ] `build_events` returns newest-first, capped, mapped `EventEntry`s.
- [ ] Scanner flag on → quota/limitrange groups + nodes + events populated; off → `enrichment is None`.
- [ ] Full suite green.
