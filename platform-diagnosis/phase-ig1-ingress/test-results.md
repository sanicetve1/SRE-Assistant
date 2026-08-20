# IG1–IG4 test results

Date: 2026-08-06

## Targeted

```text
tests/platform_diagnosis/ig1/  — 5 passed
```

## Full regression

```text
502 passed
```

## Flags verified

| Flag | Default | Effect when off |
|------|---------|-----------------|
| `DASHBOARD_INGRESS_CORRELATION` | false | No `ingress_platform` on report; no UI panel |
| `DIAGNOSTIC_PLATFORM_CAUSES` | false | No `ingress_platform_degraded` scoring |

## Deploy readiness

- Code + tests green
- Docs: `phase-ig1-ingress/README.md`, `UI-CHECKLIST.md`
- UAT ConfigMap includes `DASHBOARD_INGRESS_CORRELATION=true`
- RBAC Roles for IngressControllers + router pods in deploy manifest
