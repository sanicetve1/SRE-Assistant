# D05 — Rollback plan

| Severity | Action |
|----------|--------|
| Bad suggestions in demo | `DIAGNOSTIC_ENGINE_MODE=gather` or `shadow` immediately |
| Prompt regressions | mode `gather` keeps engine tools without binding |
| Code revert | Restore suggested_actions/format_answer flag branches |

**Never** leave `full` on in shared env until sandbox gate checklist signed.
