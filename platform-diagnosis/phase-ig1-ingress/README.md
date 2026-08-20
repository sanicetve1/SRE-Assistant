# Ingress fault correlation (IG1–IG4)

## Purpose

Correlate **shared OpenShift ingress** failures with application symptoms.
Healthy: one compact line. Degraded: impact → evidence → likely cause → actions.

## Flag

```bash
DASHBOARD_INGRESS_CORRELATION=true
```

Also needs for app-card cause attachment:

```bash
DASHBOARD_DIAGNOSIS=true
DIAGNOSTIC_PLATFORM_CAUSES=true
```

Default is **off** — existing dashboards unchanged.

## Phases shipped

| Phase | What |
|-------|------|
| IG1 | Collector (`app/scanner/ingress_platform.py`) + `ingress_platform` on flows report |
| IG2 | Compact UI indicator `#ingressPlatformPanel` |
| IG3 | Cause `ingress_platform_degraded` (Tier-2) preferred over lone `traffic_http_error` |
| IG4 | Blast-radius counts + `Shared ingress degradation` banner |

## Signals

- ClusterOperator `ingress`
- IngressControllers (`openshift-ingress-operator`)
- Router pods in `openshift-ingress` (Ready count)
- Admitted/rejected route counts from watched namespaces
- Apps with traffic/route fail correlated as blast radius

## RBAC (UAT)

See `deploy/openshift/sre-agent.yaml`:

- Role in `openshift-ingress-operator` for IngressControllers
- Role in `openshift-ingress` for pods
- Existing ClusterRole already lists ClusterOperators

## Tests

```powershell
python -m pytest tests/platform_diagnosis/ig1/ -q
python -m pytest -q
```

## UI checklist

See `platform-diagnosis/phase-ig1-ingress/UI-CHECKLIST.md`.
