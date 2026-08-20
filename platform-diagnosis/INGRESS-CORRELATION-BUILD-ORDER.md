# Ingress fault correlation — build order

Goal: detect **shared ingress** degradation and correlate it to app failures.
Not an inventory widget — compact when healthy, a finding when not.

| Phase | Deliverable | Flag |
|-------|-------------|------|
| **IG1** | Collector + `ingress_platform` on flows report | `DASHBOARD_INGRESS_CORRELATION` |
| **IG2** | Compact UI: `Ingress: Healthy / Degraded` | same |
| **IG3** | Cause `ingress_platform_degraded` + two-pass prefer over traffic 503 | + `DIAGNOSTIC_PLATFORM_CAUSES` |
| **IG4** | Blast-radius banner + impact counts | same |
| **IG5** | Docs, RBAC, UAT deploy checklist | — |

Default: flag **off** (no behavior change). Enable in `.env` / ConfigMap for UAT.

## Workflow

```text
Symptom (many apps 503 / route fail)
  → correlate IngressOperator + IngressController + router pods
  → blast radius (apps / namespaces / routes)
  → likely cause + evidence + next actions
```

## What not to build (v1)

- Tables of every router pod / Route
- Raw operator YAML browser
- Permanent Ingress tab
