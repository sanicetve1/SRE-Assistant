# Dashboard flow demo apps (Route → Service → Pods)

Three **full-stack** sample apps in `sanicetve1-dev` for testing the
Route → Service → Endpoints → Pod → Node story on the dashboard.

| App | Stack | Scenario |
|-----|-------|----------|
| **flow-healthy** | Deployment (2), Service, Route, ConfigMap | All green — 2/2 replicas, HTTP 200 |
| **flow-degraded** | StatefulSet (2), Service, Route, ConfigMap | ~50% HTTP 500 — pod-0 errors, pod-1 OK (tcp readiness keeps both in Service) |
| **flow-broken** | Deployment (2), Service, Route, ConfigMap | Recent bad deploy — `CreateContainerConfigError` (missing ConfigMap key) |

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

## Expected dashboard story (future app-flow view)

```
flow-healthy:  Route ✓ → Service ✓ → Endpoints 2 ✓ → Pods 2 Running ✓
flow-degraded: Route ✓ → Service ✓ → Endpoints 2 ⚠ → Pods 2 Running (1 returns 500) ⚠
flow-broken:   Route ✓ → Service ✓ → Endpoints 0 ✗ → Pods CreateContainerConfigError ✗
```

## Sandbox limits

- No LoadBalancer / Ingress (Routes only — correct for OCP)
- NetworkPolicy / HPA may be quota-blocked — not included
- ~6 pods + existing test-playbook pods — stay within Developer Sandbox quota
- Images: `registry.redhat.io/ubi9/python-311` (requires `oc login` to Red Hat registry)

## Cleanup

```powershell
& "D:\Projects\OCP-Agent\scripts\sandbox-app-flows\cleanup.ps1"
```

Coexists with `scripts/sandbox-test-workloads/` (pod-only playbook demos).
