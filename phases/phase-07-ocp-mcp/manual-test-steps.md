# Phase 7 — Manual verification

## A. Automated (no cluster)

1. `.\.venv\Scripts\python -m pytest tests -q` → **81 passed**
2. Dev UI **Tests** tab → Run all → 81 passed

## B. Live cluster (requires MCP server)

### 1. Prerequisites — cluster login

The MCP server is a **separate** process (not inside the agent). It talks to
OpenShift through your **kubeconfig** — the same file `kubectl` uses.

```powershell
# Install OpenShift CLI if needed, then log in (creates %USERPROFILE%\.kube\config)
oc login https://api.YOUR_CLUSTER:6443 -u YOUR_USER

# Verify
kubectl get ns
```

If `kubectl get ns` fails, fix login before starting MCP.

### 2. Start openshift-mcp-server (pick one)

**Option A — Docker Compose (agent + MCP together)**

```powershell
docker compose --profile ocp up -d --build
```

In `.env` use `MCP_SERVER_URL=http://mcp:8080` (both containers on the same network).

**Option B — Helper script (MCP only, agent already in Docker)**

```powershell
.\scripts\start-mcp-server.ps1
```

In `.env` use `MCP_SERVER_URL=http://host.docker.internal:8080`.

**Option C — npx (no Docker for MCP)**

```powershell
npx -y kubernetes-mcp-server@latest --port 8080 --disable-multi-cluster
```

Package: [kubernetes-mcp-server](https://www.npmjs.com/package/kubernetes-mcp-server)
(Red Hat’s [openshift-mcp-server](https://github.com/openshift/openshift-mcp-server)).

Health check: `curl http://localhost:8080/mcp` should respond (not connection refused).

### 3. Configure `.env`

```bash
TOOL_PROVIDERS=ocp-mcp
FACT_EXTRACTOR_PROFILE=ocp
MCP_SERVER_URL=http://host.docker.internal:8080   # Docker Desktop
WATCH_NAMESPACES=app-backend,app-frontend
OPENAI_API_KEY=sk-...
```

### 4. Restart agent

```powershell
docker compose up -d --build --force-recreate
```

Badge should read **"Phase 7 — OCP MCP + LLM + SSE"**.

### 5. Gate C conversation

1. `which pod has failed in app-backend?`
2. `what is the memory request for this pod?`

Watch progress chips (`ocp-mcp:pods_list`, `ocp-mcp:pods_get`) stream
before the answer. **State** tab should show `active_subjects` with pod
names and `facts` with `phase`, `memory_request`, etc.

### 6. Policy check

Ask the agent to delete a pod — it must refuse (read-only; `pods_delete`
is policy-denied).

## Rollback to math mode

Set in `.env`:

```bash
TOOL_PROVIDERS=mock-math
FACT_EXTRACTOR_PROFILE=math
```

Then `docker compose up -d --force-recreate`.
