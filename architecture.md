# OCP Cluster Agent — Phase 1 Architecture

## Overview

The OCP Cluster Agent is a **standalone, per-customer application** that connects to a customer's OpenShift Container Platform (OCP) API, surfaces cluster and application health on a dashboard, and provides an AI-powered investigation chat for troubleshooting failures.

- **One deployment per customer** — same Docker image, different configuration
- **Two connection modes** — in-cluster or external (jump server)
- **Read-only in Phase 1** — inspects cluster state, suggests fixes, never executes changes

---

## High-Level Architecture

```mermaid
flowchart TB
    subgraph users [Users]
        Engineer[PlatformEngineer]
    end

    subgraph agentApp [OCPClusterAgent_OurCode]
        UI[WebUI]
        API[FastAPIBackend]
        Scanner[HealthScanner]
        Orchestrator[AgentOrchestrator]
        MCPClient[MCPClient]
        Allowlist[ToolAllowlist]
        ConnLayer[ConnectionLayer]
    end

    subgraph mcpLayer [openshift-mcp-server_RedHat]
        MCPTools[MCPReadOnlyTools]
    end

    subgraph customer [CustomerEnvironment]
        OCPAPI[OCP_Kubernetes_API]
    end

    subgraph llm [LLMProvider]
        LLM[OpenAICompatibleAPI]
    end

    Engineer --> UI
    UI --> API
    API --> Scanner
    API --> Orchestrator
    Scanner --> ConnLayer
    Orchestrator --> Allowlist
    Allowlist --> MCPClient
    Orchestrator --> LLM
    MCPClient --> MCPTools
    MCPTools --> ConnLayer
    ConnLayer --> OCPAPI
```

---

## Deployment Modes

The same application binary supports two deployment topologies. Only the **connection configuration** changes.

### Mode A — In-Cluster

The agent runs as a pod inside the customer's OCP cluster.

```mermaid
flowchart LR
    subgraph ocpCluster [CustomerOCPCluster]
        subgraph agentNS [Namespace_openshift-agent]
            AgentPod[AgentContainer]
            MCPPod[MCP_Sidecar]
            SA[ServiceAccount]
        end
        API[OCP_API_Server]
    end

    User[User] --> Route[OCPRoute]
    Route --> AgentPod
    AgentPod --> MCPPod
    AgentPod --> SA
    MCPPod --> SA
    SA --> API
```

| Aspect | Detail |
|--------|--------|
| Auth | In-cluster ServiceAccount token (auto-mounted) |
| MCP | Sidecar container in same pod |
| Exposure | OCP Route |
| Config | `CONNECTION_MODE=in-cluster` |

### Mode B — External (Jump Server)

The agent runs on a VM or container host outside the cluster.

```mermaid
flowchart LR
    subgraph jumpServer [JumpServer]
        AgentCtr[AgentContainer]
        MCPCtr[MCPContainer]
        Env[OCP_TOKEN_or_Kubeconfig]
    end

    subgraph ocpCluster [CustomerOCPCluster]
        API[OCP_API_Server]
        SA[ReadOnlyServiceAccount]
    end

    User[User] --> AgentCtr
    AgentCtr --> MCPCtr
    AgentCtr --> Env
    MCPCtr --> Env
    Env -->|"HTTPS port 6443"| API
    SA -.->|"token issued from"| Env
```

| Aspect | Detail |
|--------|--------|
| Auth | `OCP_API_URL` + bearer token, or kubeconfig file |
| MCP | Second container in Docker Compose |
| Exposure | Host port or reverse proxy |
| Config | `CONNECTION_MODE=external` |
| Prerequisite | Jump server network path to OCP API |

---

## Component Responsibilities

| Component | Owner | Responsibility |
|-----------|-------|----------------|
| **Web UI** | Us | Health dashboard, investigation chat, connection status |
| **FastAPI Backend** | Us | REST/SSE API, routes requests to scanner and agent |
| **Connection Layer** | Us | Abstracts in-cluster vs external auth; validates on startup |
| **Health Scanner** | Us | Deterministic pass/warn/fail checks for dashboard |
| **Agent Orchestrator** | Us | LLM tool-calling loop, reasoning, answer formatting |
| **Tool Allowlist** | Us | Blocks mutating MCP tools in Phase 1 |
| **MCP Client** | Us | Discovers and invokes tools on openshift-mcp-server |
| **openshift-mcp-server** | Red Hat | Wraps OCP/K8s APIs as MCP tools for investigation |
| **LLM Provider** | External | Language model for reasoning (OpenAI-compatible API) |
| **OCP API** | Customer | Source of truth for all cluster state |

---

## Investigation Chat — Sequence Diagram

This is the primary flow when a user asks a troubleshooting question.

```mermaid
sequenceDiagram
    actor User as PlatformEngineer
    participant UI as WebUI
    participant API as FastAPIBackend
    participant Orch as AgentOrchestrator
    participant LLM as LLMProvider
    participant Allow as ToolAllowlist
    participant MCP as MCPClient
    participant OCPMCP as openshift-mcp-server
    participant Conn as ConnectionLayer
    participant OCP as OCP_API

    User->>UI: "Why is payment-service crashing in app-backend?"
    UI->>API: POST /api/chat (SSE stream)
    API->>Orch: Start investigation

    Orch->>MCP: list_tools()
    MCP->>OCPMCP: MCP tools/list
    OCPMCP-->>MCP: All available tools
    MCP->>Allow: Filter to read-only tools
    Allow-->>Orch: Allowed tools schema

    Orch->>LLM: User question + allowed tools
    LLM-->>Orch: tool_call pods_list_in_namespace(app-backend)

    Orch->>Allow: Verify tool is allowed
    Allow-->>Orch: Approved
    Orch->>MCP: call_tool(pods_list_in_namespace)
    MCP->>OCPMCP: MCP tools/call
    OCPMCP->>Conn: K8s API request
    Conn->>OCP: GET /api/v1/namespaces/app-backend/pods
    OCP-->>Conn: Pod list JSON
    Conn-->>OCPMCP: Response
    OCPMCP-->>MCP: Tool result
    MCP-->>Orch: Pod in CrashLoopBackOff

    Orch->>LLM: Tool result + continue
    LLM-->>Orch: tool_call pods_log(payment-service-xyz)

    Orch->>MCP: call_tool(pods_log)
    MCP->>OCPMCP: MCP tools/call
    OCPMCP->>OCP: GET pod logs
    OCP-->>OCPMCP: Log lines
    OCPMCP-->>Orch: Error stack trace

    Orch->>LLM: tool_call events_list(app-backend)
    Note over Orch,LLM: Agent may call multiple tools before answering

    Orch->>LLM: All evidence collected
    LLM-->>Orch: Structured answer

    Orch-->>API: Finding + Evidence + Cause + Suggested oc commands
    API-->>UI: SSE stream chunks
    UI-->>User: Rendered investigation result
```

---

## Health Dashboard — Sequence Diagram

The dashboard does **not** use MCP. It calls the OCP API directly via the connection layer for aggregated health checks.

```mermaid
sequenceDiagram
    actor User as PlatformEngineer
    participant UI as WebUI
    participant API as FastAPIBackend
    participant Scanner as HealthScanner
    participant Conn as ConnectionLayer
    participant OCP as OCP_API

    User->>UI: Open dashboard (or auto-refresh every 60s)
    UI->>API: GET /api/health

    par Platform checks
        Scanner->>Conn: get_cluster_operators()
        Conn->>OCP: GET clusteroperators
        OCP-->>Scanner: Operator conditions
    and
        Scanner->>Conn: get_nodes()
        Conn->>OCP: GET nodes
        OCP-->>Scanner: Node readiness
    and
        Scanner->>Conn: get_cluster_version()
        Conn->>OCP: GET clusterversion
        OCP-->>Scanner: Upgrade status
    end

    loop For each WATCH_NAMESPACE
        Scanner->>Conn: get_deployments(ns)
        Scanner->>Conn: get_pods(ns)
        Scanner->>Conn: get_events(ns)
        Conn->>OCP: API calls
        OCP-->>Scanner: Workload state
    end

    Scanner-->>API: HealthReport (pass/warn/fail per check)
    API-->>UI: JSON health report
    UI-->>User: Color-coded dashboard cards
```

---

## MCP Integration

### What openshift-mcp-server provides

Red Hat's [openshift-mcp-server](https://github.com/openshift/openshift-mcp-server) is a co-located service that exposes OCP/Kubernetes API access as **MCP tools** the agent can call during investigation.

| Toolset | Phase 1 use | Example tools |
|---------|-------------|---------------|
| `core` | Yes | `pods_list`, `pods_get`, `pods_log`, `events_list`, `resources_list`, `resources_get`, `namespaces_list` |
| `openshift` | Yes | OCP diagnostics, must-gather planning |
| `cluster-diagnostics` | Yes | Cluster troubleshooting helpers |

### What we build around MCP

```mermaid
flowchart LR
    subgraph ourCode [OurCode]
        Orch[AgentOrchestrator]
        Client[MCPClient]
        Allow[ToolAllowlist]
    end

    subgraph redhat [RedHat]
        MCP[openshift-mcp-server]
    end

    Orch --> Allow
    Allow -->|"only read tools"| Client
    Client -->|"MCP protocol HTTP"| MCP
```

**Tool allowlist (Phase 1)** — mutating tools are blocked:

| Allowed | Blocked |
|---------|---------|
| `pods_list`, `pods_get`, `pods_log` | `pods_delete`, `pods_exec`, `pods_run` |
| `events_list` | `resources_create_or_update` |
| `resources_list`, `resources_get` | Any write/delete tool |
| `namespaces_list`, `projects_list` | |
| `nodes_top` | |

### Why not MCP for the dashboard?

MCP tools are **atomic** (list pods, get one resource). The dashboard needs **aggregated** pass/warn/fail across many resource types in a single structured report. That logic is custom-built in the health scanner.

---

## Connection Layer

All cluster access — whether from the health scanner or openshift-mcp-server — goes through the customer's OCP API using one of two auth methods.

```mermaid
flowchart TB
    subgraph app [Application]
        Factory[connection/factory.py]
        Validate[connection/validate.py]
    end

    Factory -->|"CONNECTION_MODE=in-cluster"| InCluster[load_incluster_config]
    Factory -->|"CONNECTION_MODE=external"| External[API_URL + token or kubeconfig]

    InCluster --> OCPAPI[OCP_API]
    External --> OCPAPI

    Validate -->|"on startup"| OCPAPI
    Validate -->|"GET /api/connection/status"| Status[Cluster version + health]
```

### Per-customer configuration

```bash
# Shared
WATCH_NAMESPACES=app-frontend,app-backend,app-data
LLM_API_BASE=https://api.openai.com/v1
LLM_API_KEY=<secret>
LLM_MODEL=gpt-4o

# In-cluster
CONNECTION_MODE=in-cluster

# External
CONNECTION_MODE=external
OCP_API_URL=https://api.ocp.customer.example.com:6443
OCP_TOKEN=<read-only-service-account-token>
VERIFY_SSL=true
```

---

## API Endpoints (Phase 1)

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/connection/status` | GET | Connection mode, cluster version, reachability |
| `/api/health` | GET | Full health report for dashboard |
| `/api/chat` | POST | Investigation chat (SSE streaming) |
| `/health` | GET | App liveness probe |

---

## Security Model (Phase 1)

| Rule | Implementation |
|------|----------------|
| Read-only cluster access | ClusterRole with `get`, `list`, `watch` only |
| No mutating MCP tools | Tool allowlist blocks write/delete/exec tools |
| No command execution | Agent suggests `oc` commands; never runs them |
| Secret redaction | Tokens and secrets stripped from logs and chat output |
| Evidence required | Every finding must cite API data |
| Per-customer isolation | Separate deployment and credentials per customer |

---

## Project Structure

```
ocp-cluster-agent/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── connection/
│   │   ├── factory.py
│   │   └── validate.py
│   ├── scanner/
│   │   └── health.py
│   ├── agent/
│   │   ├── orchestrator.py
│   │   └── prompts.py
│   ├── tools/
│   │   ├── mcp_client.py
│   │   └── tool_allowlist.py
│   └── schemas/
├── web/
├── deploy/
│   ├── in-cluster/
│   ├── external/
│   └── shared/
├── docs/
│   └── architecture.md          # this file
├── Dockerfile
├── docker-compose.yaml
└── requirements.txt
```

---

## Technology Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.12, FastAPI, uvicorn |
| K8s client | `kubernetes` Python client |
| Investigation tools | openshift-mcp-server (co-located) |
| LLM | OpenAI-compatible API (pluggable) |
| Frontend | HTML/HTMX or React (TBD) |
| In-cluster deploy | OCP Deployment + Route |
| External deploy | Docker Compose |

---

## Out of Scope (Phase 1)

- Multi-tenant single deployment (one app serving many customers)
- Executing remediation commands
- Prometheus / Alertmanager metrics integration
- OAuth / SSO for UI
- Multi-cluster / ACM fleet management
- Custom MCP tool authoring (use openshift-mcp-server as-is)

---

## Future Phases

| Phase | Addition |
|-------|----------|
| 1.5 | OAuth on Route, audit logging |
| 2 | Prometheus query tools, per-team RBAC |
| 3 | Custom MCP tools, controlled remediation with approval gate |
| 4 | Multi-cluster via ACM hub API |
