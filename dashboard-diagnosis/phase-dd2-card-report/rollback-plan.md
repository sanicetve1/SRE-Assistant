# DD2 — Rollback plan

| Change | Rollback |
|--------|----------|
| Card diagnosis rendering in `index.html` | Guarded by `if (diagnosis)`; remove the render block to restore prior card |
| Chat seed carries `diagnosis` | Revert to seed-only hand-off (DD1/D06 behavior) |
| CSS additions | Remove new `.diagnosis-*` rules |

**Risk:** Low — frontend-only. If `DASHBOARD_DIAGNOSIS=false` there is no `diagnosis` in the payload, so the new render block is never entered and the dashboard looks exactly as today.
