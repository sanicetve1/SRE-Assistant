# D04 — Passing criteria

- [ ] Mode `gather`: LLM final answer with `needs_probe` → deferred; tool runs
- [ ] After probe, diagnose updates; eventually `complete` or `inconclusive`
- [ ] Mode `off`: existing investigation force-gather tests still pass
- [ ] Failed probe does not re-queue forever
- [ ] Iteration cap still enforced
- [ ] Shadow parity tests still pass when mode=`shadow`
- [ ] Full suite green default `off`
