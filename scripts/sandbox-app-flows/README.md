# Dashboard flow demo apps (Route → Service → Pods)

Three **full-stack** sample apps in `sanicetve1-dev` for testing the
Route → Service → Endpoints → Pod → Node story on the dashboard.

| App | Stack | Scenario |
|-----|-------|----------|
| **flow-healthy** | Deployment (2), Service, Route, ConfigMap, Secret, PVC, HPA, PDB, ServiceAccount | All green — real CPU/memory metrics, full platform inventory |
| **flow-degraded** | StatefulSet (2), Service, Route, ConfigMap, Secret, PDB, **NetworkPolicy** | ~50% HTTP 500 + real metrics; platform section shows NP/PDB; diagnosis `traffic_http_error` |
| **flow-broken** | Deployment (2), Service, Route, ConfigMap, Secret, PVC | Bad ConfigMap key — enrichment shows Secret/PVC refs while pods Pending |

Label: `demo.ocp-agent.io/suite=app-flows`

## Prerequisites

```powershell
& "D:\Program\OC\oc.exe" whoami
& "D:\Program\OC\oc.exe" project sanicetve1-dev
```

## Deploy

```powershell
& "D:\Projects\OCP-Agent\scripts\sandbox-app-flows\deploy.ps1"
```

## Verify flow chain

```powershell
# Objects
& "D:\Program\OC\oc.exe" get deploy,statefulset,rs,svc,route,pod,endpoints -n sanicetve1-dev -l demo.ocp-agent.io/suite=app-flows

# Healthy — always 200
curl -k "https://$(oc get route flow-healthy -o jsonpath='{.spec.host}')"

# Degraded — run 10 times; ~half return 500
1..10 | ForEach-Object { curl -sk "https://$(oc get route flow-degraded -o jsonpath='{.spec.host}')" }

# Broken — deployment 0/2, endpoints empty, route exists but no backends
& "D:\Program\OC\oc.exe" get deploy flow-broken -n sanicetve1-dev
& "D:\Program\OC\oc.exe" get endpoints flow-broken -n sanicetve1-dev
```

## Expected dashboard story

```
flow-healthy:  metrics bars + HPA/PDB/PVC/Secret + diagnosis healthy
flow-degraded: metrics bars + NP/PDB + diagnosis traffic_http_error (~50% HTTP 500)
flow-broken:   ConfigMap/Secret/PVC inventory + diagnosis config_key_missing
```

## Sandbox limits

- No LoadBalancer / Ingress (Routes only — correct for OCP)
- NetworkPolicy on **flow-degraded** blocks ingress from the Route (by design for PD demo)
- HPA/PDB/PVC/Secret on **flow-healthy** for enrichment metrics
- ~6 pods + platform objects — within Developer Sandbox quota
- Images: `registry.redhat.io/ubi9/python-311` (requires `oc login` to Red Hat registry)

## Dashboard flags (agent `.env`)

```env
DASHBOARD_DIAGNOSIS=true
DASHBOARD_PROBE_ROUTES=true
APP_CARD_ENRICHMENT=true
DIAGNOSTIC_PLATFORM_CAUSES=true
```

## Cleanup

```powershell
& "D:\Projects\OCP-Agent\scripts\sandbox-app-flows\cleanup.ps1"
```

Coexists with `scripts/sandbox-test-workloads/` (pod-only playbook demos).
