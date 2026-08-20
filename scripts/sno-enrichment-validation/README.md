# SA0 / SA1 — SNO enrichment validation

Prove that full-cluster metrics and platform enrichment show on the SRE Agent dashboard (not a thin sandbox NS).

## What gets deployed (`sre-validate`)

| Object | Purpose |
|--------|---------|
| ResourceQuota + LimitRange | NS platform panel |
| `metrics-probe` Deploy/Svc/Route + PVC + Secret + SA | Live CPU/mem burn, requests/limits |
| NetworkPolicy (allow-all ingress) | NP count / traffic posture |
| `validate-crashloop` | Fail card + SA1 change/digest line |

## Deploy

```powershell
cd D:\Projects\OCP-Agent
# workloads only
& .\scripts\sno-enrichment-validation\deploy.ps1

# workloads + RBAC for in-cluster agent SA
& .\scripts\sno-enrichment-validation\deploy.ps1 -ApplyRbac
```

## Agent config (required)

In-cluster ConfigMap / local `.env`:

```env
WATCH_NAMESPACES=sre-validate
APP_CARD_ENRICHMENT=true
DASHBOARD_CHANGE_DIGEST=true
ENABLE_CACHE_FIRST_RUNTIME=true
```

**Local Docker agent** (after updating `.env`):

```powershell
docker compose --profile ocp up -d --build --force-recreate agent
```

**In-cluster agent** (when API is reachable):

```bat
oc set env deploy/ocp-agent -n ocp-agent WATCH_NAMESPACES=sre-validate APP_CARD_ENRICHMENT=true DASHBOARD_CHANGE_DIGEST=true
oc rollout restart deploy/ocp-agent -n ocp-agent
```

## Checklist

See [CHECKLIST.md](./CHECKLIST.md).

## Cleanup

```bat
oc delete project sre-validate
```
