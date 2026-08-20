# UI checklist — React migration

## After deploy

1. Open `/` — React shell (SRE Agent), not legacy HTML chrome.
2. `/legacy` still loads the old dashboard.
3. Namespace selector scopes the summary list.
4. Default list uses summary (fast); timing strip shows **List** ms.
5. **Investigate** opens drawer; **Detail** ms updates; hops/diagnosis visible.
6. Filters: All / Failing / Routes / Demo; Run check now refreshes.
7. Ingress panel when `DASHBOARD_INGRESS_CORRELATION=true`.
8. Cluster tab loads health checks.
9. Chat nav works; can send a message (SSE).
10. No broken Dashboard ↔ Chat links.
