# SRE-Assistant

OpenShift / Kubernetes **investigation agent** — a LangGraph-based chat assistant that gathers read-only cluster evidence via MCP, remembers context across turns, and explains what it found.

Built incrementally in seven phases; roadmap for structured findings and playbooks is in [roadmap.md](roadmap.md).

## What it does

- Chat UI with SSE streaming progress (tools, evidence, answer)
- Session memory: pods, facts, and “this pod” reference resolution
- Read-only OCP tools via [kubernetes-mcp-server](https://github.com/containers/kubernetes-mcp-server)
- Policy engine: default deny; namespace scope via `WATCH_NAMESPACES`
- Docker: agent container + optional MCP sidecar

## Quick start

```powershell
# 1. Copy env template and add your OpenAI key locally (never commit .env)
copy .env.example .env

# 2. Log in to OpenShift (creates %USERPROFILE%\.kube\config)
oc login --token=... --server=https://api....openshiftapps.com:6443

# 3. Start agent + MCP
docker compose --profile ocp up -d --build

# 4. Open UI
# http://localhost:8000
```

For math-only local dev (no cluster), set in `.env`:

```bash
TOOL_PROVIDERS=mock-math
FACT_EXTRACTOR_PROFILE=math
```

## Docs

| Doc | Purpose |
|-----|---------|
| [phases/BUILD-ORDER.md](phases/BUILD-ORDER.md) | Phases 1–7 build history |
| [roadmap.md](roadmap.md) | Next features (structured reports, playbooks) |
| [Architecture-nodes.md](Architecture-nodes.md) | Agent graph design |
| [architecture.md](architecture.md) | Platform / deployment context |

## Tests

```powershell
.\.venv\Scripts\python -m pytest tests -q
```

## Git workflow (after each phase)

```powershell
.\scripts\phase-git-push.ps1 -Message "Phase 7 — OCP MCP complete"
```

Runs tests, secret scan, commit, and push. See `scripts/verify-no-secrets.ps1`.

## Security

- **Never commit** `.env` — it is gitignored
- Copy `.env.example` for required variables
- Write/exec cluster tools are policy-blocked in the current build

## Author

[sanicetve1](https://github.com/sanicetve1)
