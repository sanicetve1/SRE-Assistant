# Phase 7 — OCP MCP provider swap

> **Depends on:** Phase 6 (SSE API) — PASSED 2026-07-14
> **Requires for live demo:** openshift-mcp-server + cluster credentials

## Goal

Swap `MockMathProvider` for `OCPMCPProvider` and the `ocp` FactExtractor
profile — **same graph, same nodes**, real cluster investigation (Gate C).

## In scope

| Component | File | Notes |
|-----------|------|-------|
| MCP client | `app/tools/mcp_client.py` | JSON-RPC `tools/list` + `tools/call` to `/mcp` |
| OCP provider | `app/tools/providers/ocp_mcp.py` | Filters MCP catalog to read-only allowlist |
| Tool metadata | `app/tools/ocp_tools.py` | Allowed tools, categories, param schemas |
| OCP policy | `app/tools/policy_rules.py` | `OCP_RULES` — read allow + explicit deny for mutating tools |
| Namespace scope | `app/tools/policy.py` | `WATCH_NAMESPACES` enforced on namespace-scoped calls |
| OCP FactExtractor | `app/agent/fact_extractor.py` | Pods, memory limits, events from tool JSON |
| OCP prompt | `app/agent/prompts.py` | Investigation-focused system prompt |
| Registry | `app/tools/registry.py` | `ocp-mcp` provider registration |

## Configuration (.env)

```bash
TOOL_PROVIDERS=ocp-mcp
FACT_EXTRACTOR_PROFILE=ocp
MCP_SERVER_URL=http://localhost:8080        # appends /mcp automatically
WATCH_NAMESPACES=app-frontend,app-backend,app-data
OPENAI_API_KEY=sk-...
```

To keep math mode for local testing, leave `TOOL_PROVIDERS=mock-math`.

## Running openshift-mcp-server

The MCP server must be reachable at `MCP_SERVER_URL` before cluster
questions work. Typical local setup:

```bash
# Example — after oc login (creates ~/.kube/config)
npx -y kubernetes-mcp-server@latest --port 8080 --disable-multi-cluster
```

Or use the helper script / Docker Compose profile (see below).

From Docker Desktop on Windows, use `host.docker.internal`:

```bash
MCP_SERVER_URL=http://host.docker.internal:8080
```

Then `docker compose up -d --build --force-recreate`.

## Gate C demo

```
T1  which pod has failed in app-backend?     → redis-abc CrashLoopBackOff
T2  what is the memory request for this pod?  → 512Mi (payment-service-xyz)
```

## Tests without a cluster

`tests/phase07/fake_mcp.py` provides canned pod JSON. All 14 Phase 7 tests
use `FakeMCPClient` — zero cluster cost. Phases 1–6 are protected by a
conftest fixture that forces `mock-math` unless a test overrides.

## Out of scope

- Dashboard / connection layer (`app/connection/` — separate per architecture.md)
- Write/exec remediation (Phase 3 preview nodes)
- OAuth `user_id` from tokens
