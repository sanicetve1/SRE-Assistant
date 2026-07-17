# D03 — Passing criteria

- [ ] Mode `off`: `diagnosis` is null/absent after chat turn
- [ ] Mode `shadow`: `diagnosis` populated on OCP investigate turns when evidence exists
- [ ] Golden answer parity: `off` vs `shadow` identical for fixed fake LLM fixtures
- [ ] Clarifying status: engine not run
- [ ] Math profile: engine not run
- [ ] Failures in diagnose() are caught; format_answer still succeeds (engine never breaks chat)
- [ ] Full regression green with default `off`
