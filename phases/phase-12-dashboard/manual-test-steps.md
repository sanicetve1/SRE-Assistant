# Phase 12 — Manual test steps

## Prerequisites

- `oc login` completed; kubeconfig at `%USERPROFILE%\.kube\config`
- Sandbox workloads deployed: `.\scripts\sandbox-test-workloads\deploy.ps1`
- Agent running: `docker compose --profile ocp up -d --build`

## Steps

1. Open http://localhost:8000 — **Dashboard** tab is default
2. Confirm header health pill shows `fail` or `warn` if `test-imagepull` exists
3. Confirm cards:
   - `sanicetve1-dev:pods` → **fail** with `test-imagepull`
   - `cluster_operators`, `nodes`, `cluster_version` → **no access** (sandbox)
4. Wait 60s or click **Refresh** — cards update without error
5. Click the failing pods card → switches to **Chat** with investigate prompt
6. Send the prompt — investigation chat still works (Phase 11 copy commands)
7. Switch back to Dashboard — chat unchanged

## API checks

```powershell
Invoke-RestMethod http://localhost:8000/api/connection/status
Invoke-RestMethod http://localhost:8000/api/health
```
