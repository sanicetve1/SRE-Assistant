# Phase 13 — Manual test steps

## Prerequisites

- Phase 12 dashboard working; agent: `docker compose --profile ocp up -d --build`
- Sandbox app flows deployed: `.\scripts\sandbox-app-flows\deploy.ps1`
- Namespace `sanicetve1-dev` in `WATCH_NAMESPACES`

## Steps

1. Open http://localhost:8000 → **Dashboard → Apps**
2. Confirm **All** filter shows `flow-healthy`, `flow-broken`, `flow-degraded`
3. Select **Failing** — `flow-healthy` hidden; `flow-broken` visible
4. Select **Demo** — only `flow-*` apps (no `modelmesh-serving`)
5. Select **Routes** — apps with external routes only
6. On `flow-broken` card:
   - Read **insight** line under the header
   - Click expand on **Pods** hop — see pod names and `CreateContainerConfigError`
   - See recent **event** snippet in evidence
   - Click **Copy** on `oc describe pod` — paste in terminal; command is valid
7. On `flow-healthy` — hops do not require expand (or expand shows minimal/empty evidence)
8. Click failing card body (not copy button) — still drills to Chat investigate prompt

## API checks

```powershell
Invoke-RestMethod "http://localhost:8000/api/apps/flows?filter=failing"
Invoke-RestMethod "http://localhost:8000/api/apps/flows?filter=demo"
```

Confirm `hops[].evidence` and `hops[].commands` on failing apps.
