# OCP Cluster Agent — Agent Graph Architecture

> **System context:** This document covers only the **investigation agent** (graph, state, tools). For deployment, dashboard, connection layer, and security model, see [architecture.md](architecture.md).

---

## 1. Purpose

This document defines how the OCP investigation chat agent is built as an **explicit graph** — not an implicit tool-calling loop.

It answers three questions:

1. **How does the agent think and act?** — Seven named nodes with clear routing rules.
2. **How does it remember context across messages?** — Versioned session state persisted via a `SessionStore` abstraction (LangGraph checkpointer in Phase 1).
3. **How do we add new tools or MCP servers later?** — A pluggable tool-provider layer that the graph never talks to directly.

The health dashboard, connection layer, and deployment topologies are unchanged and remain documented in [architecture.md](architecture.md).

---

## 2. Design Principles

| Principle | What it means |
|-----------|---------------|
| **Graph, not loop** | Agent behavior is a fixed set of nodes and edges. Routing is explicit and testable — not buried inside one orchestrator function. |
| **Session memory** | Each chat session (`thread_id`) remembers active subjects, facts, and recent messages so follow-up questions like "this pod" work without re-asking. |
| **Stable for tools** | New MCP servers or tool sources are added as **providers** below the graph. Tool additions never require graph rewrites. |
| **Evolvable for workflows** | New behaviors (approval gates, verify loops) add nodes and edges via phase-aware graph compilation — not a new orchestrator. |
| **Versioned state** | Every checkpoint carries `schema_version`. State shape changes use explicit migrations on load. |
| **Hints not truth** | `resolve_references` produces resolution **hints** with confidence scores — not hard bindings. Low confidence triggers clarification. |
| **Policy outside the graph** | Read-only vs write vs exec rules live in a policy engine with default-deny semantics — not inside LLM prompts or node logic. |
| **Phase-aware compilation** | Phase 3 execution nodes (approval, remediate, verify) are compiled into the graph only when enabled — Phase 1 code stays simple and secure. |

---

## 3. Three Layers

The agent is split into three layers. **Only Layer 3 changes** when you add tools.

```mermaid
flowchart TB
    subgraph layer1 [Layer1_Graph]
        nodes["7 core nodes + optional Phase3 nodes"]
    end

    subgraph layer2 [Layer2_ToolRouter]
        registry[ProviderRegistry]
        selector[ToolSelector]
        policy[ToolPolicyEngine]
    end

    subgraph layer3 [Layer3_Providers]
        ocpMCP["OCPMCPProvider"]
        promMCP["PrometheusMCPProvider - Phase2"]
        remedMCP["RemediationMCPProvider - Phase3"]
    end

    layer1 --> layer2
    policy --> registry
    policy --> selector
    registry --> ocpMCP
    registry --> promMCP
    registry --> remedMCP
```

| Layer | Stable? | Responsibility |
|-------|---------|----------------|
| **Layer 1 — Graph** | Stable for tools; evolvable for workflows | Load session, resolve references, select tools, think, run tools, answer, save session |
| **Layer 2 — Tool Router** | Yes | Merge tool lists; filter relevant tools per turn; enforce policy before every call |
| **Layer 3 — Providers** | You extend | One class per MCP or tool source; implements `list_tools` + `call_tool` |

**Rule:** Adding Prometheus, custom remediation, or a second MCP server = new provider class + config entry + policy rules. **Never rewrite Layer 1 for tool additions.**

---

## 4. Technology Choices

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Graph framework | **LangGraph** | Stateful graphs, conditional edges, built-in checkpoints, `interrupt` for approval gates (Phase 3) |
| Session storage | **`SessionStore` abstraction** over LangGraph checkpointer (SQLite Phase 1) | Nodes depend on interface, not SQLite/LangGraph internals; swappable to Postgres/Redis |
| Session identity | `thread_id = "{user_id}:{conversation_id}"` | Phase 1.5 OAuth-ready; sessions isolated per user |
| Tool extensibility | **Tool Provider Registry** | Single interface; graph calls registry, not MCP directly |
| Tool selection | **ToolSelector** (Layer 2) | Prevents tool-schema bloat when multiple MCPs are registered |
| Policy | **Tool Policy Engine** (default deny) | Structured `PolicyRule` config; gates read / write / exec per phase |
| Fact extraction | **FactExtractor** (rules-first) | Consistent `facts` and `active_subjects` updates; not ad hoc per node |
| LLM | OpenAI-compatible API | Same as [architecture.md](architecture.md) |

---

## 5. The Graph — Seven Core Nodes (Phase 1)

Every user message triggers **one run** through the graph. At the end, the graph checkpoints session state and waits for the next message.

```mermaid
flowchart TB
    startNode([UserMessage]) --> loadSession[load_session]
    loadSession --> resolveRefs[resolve_references]
    resolveRefs -->|"confidence_ok"| selectTools[select_tools]
    resolveRefs -->|"confidence_low"| formatAnswer[format_answer]
    selectTools --> agentThink[agent_think]
    agentThink -->|"tool_calls"| runTools[run_tools]
    runTools --> agentThink
    agentThink -->|"ready_or_max_iters"| formatAnswer
    formatAnswer --> saveSession[save_session]
    saveSession --> endNode([WaitForNextMessage])
```

### Node descriptions

#### `load_session`

Loads session state via `SessionStore` for the current `thread_id`. Seeds run-scoped fields for this turn while preserving session-scoped `active_subjects`, `facts`, and `messages_recent` from prior turns.

On load:

1. If `schema_version < CURRENT_VERSION`, run `migrate_state(old) → new`
2. Increment `turn_count`
3. Reset run-scoped fields (`evidence_this_turn`, `iteration_count`, etc.)

If this is the first message in a session, starts with `schema_version = 1`, empty `active_subjects`, and empty `facts`.

#### `resolve_references`

Produces **resolution hints** — not hard bindings — before tool selection or LLM reasoning.

| User says | Resolution strategy | Typical confidence |
|-----------|--------------------|--------------------|
| "this pod" | `active_subjects[0]` where `type=pod` | 0.9 |
| "that namespace" | `active_subjects[0]` where `type=namespace` | 0.9 |
| "the crashing one" | subject from most recent fact with failure status | 0.7 |
| "payment-service" (one match in subjects) | match in `active_subjects` | 0.85 |
| "payment-service" (multiple matches) | multiple hints returned | 0.4 |
| New explicit name in question | new hint; pushed to subjects on save | 1.0 |

Output:

- `resolution_hints: list[ResolutionHint]` — candidates with confidence and reason
- `resolution_confidence: float` — max confidence across hints

**Low confidence threshold:** 0.6 (configurable via `RESOLUTION_CONFIDENCE_THRESHOLD`). Below threshold → route to `format_answer` with a clarifying question; no tool calls.

#### `select_tools`

Filters the merged provider tool list to a relevant subset before the LLM sees the schema. Invokes `ToolSelector` (Layer 2).

| Phase | Behavior |
|-------|----------|
| Phase 1 | Pass through OCP MCP read tools scoped to `WATCH_NAMESPACES` and resolved namespace hints (~20 tools) |
| Phase 2+ | Intent and namespace filtering when multiple providers are registered (e.g. OCP + Prometheus) |

Output: `selected_tools: list[ToolSchema]` — only these are passed to `agent_think`.

#### `agent_think`

One LLM turn. The model sees: user question, `messages_recent`, `messages_summary`, `resolution_hints`, prior `facts`, and `selected_tools` (post-policy).

The model either:

- Returns **tool calls** → route to `run_tools`
- Signals **ready to answer** → route to `format_answer`
- Hits **max iterations** → route to `format_answer` with partial evidence

#### `run_tools`

For each tool call from `agent_think`:

1. **Policy check** — is this tool allowed? (default deny for unknown tools)
2. **Scope check** — namespace within `WATCH_NAMESPACES` and user RBAC (Phase 2)
3. **Provider routing** — parse namespaced tool ID (e.g. `ocp-mcp:pods_list`) and dispatch to provider
4. **Execute** — call provider; redact secrets from result
5. **Append** — add summarized result to `evidence_this_turn` (raw payloads not stored in `messages_recent`)

Always routes back to `agent_think` for the next reasoning step. Independent tool calls within one batch may execute in parallel inside this node.

#### `format_answer`

Produces the final user-facing response and optional structured output:

- **Finding** — what is wrong or what was found
- **Evidence** — citations from tool results (API data, not guesses)
- **Cause** — root cause hypothesis grounded in evidence
- **Suggested commands** — `oc` commands for the engineer to run manually (Phase 1 only; not executed)
- **Clarification** — disambiguation question when `resolution_confidence` is low

#### `save_session`

Updates session-scoped state before checkpointing via `SessionStore`:

1. Append user message and assistant answer to `messages_recent` (enforce turn limit; truncate oldest with log warning)
2. Call **`FactExtractor`** to derive new `facts` and updated `active_subjects` from `evidence_this_turn` and `resolution_hints` — nodes do not write facts inline
3. Prune `active_subjects` and per-subject `facts` per memory limits (Section 6)
4. Reset run-scoped fields for the next turn
5. Persist checkpoint

### Routing table

| From | Condition | To |
|------|-----------|-----|
| `resolve_references` | `resolution_confidence >= threshold` | `select_tools` |
| `resolve_references` | `resolution_confidence < threshold` | `format_answer` (clarification) |
| `select_tools` | always | `agent_think` |
| `agent_think` | LLM returned tool calls AND `iteration_count < max` | `run_tools` |
| `agent_think` | LLM signals ready OR `iteration_count >= max` | `format_answer` |
| `run_tools` | always (after execution) | `agent_think` |
| `format_answer` | always | `save_session` |
| `save_session` | always | END (wait for next user message) |

Default `max` iterations: **10** tool-call rounds per user message (configurable).

---

## 6. State Schema

All state lives in one versioned `AgentState` object passed through every node. It has two scopes plus top-level metadata.

### Top-level metadata

| Field | Type | Purpose |
|-------|------|---------|
| `schema_version` | `int` | Starts at `1`; increment on breaking shape changes |
| `turn_count` | `int` | Conversation turn counter; incremented in `load_session` |

**Migration on load:** If `schema_version < CURRENT_VERSION`, `load_session` runs `migrate_state()`. Documented versions:

| Version | Change |
|---------|--------|
| 1 | Initial schema (`active_subjects`, `messages_recent`, `facts`, etc.) |

> Future v2 example (placeholder): migrate legacy `entities.focus_pod` scalar → `active_subjects[0]`.

### Session scope — survives across user messages

| Field | Type | Purpose |
|-------|------|---------|
| `messages_recent` | `list[Message]` | Last N turns (default N=20); fed to LLM |
| `messages_summary` | `str \| None` | Compressed summary of older turns (reserved; Phase 2 LLM summarization) |
| `active_subjects` | `list[Entity]` | Stack of subjects discussed (most recent first) |
| `facts` | `list[Fact]` | Durable discoveries keyed by subject |

```python
class Entity(TypedDict):
    type: str               # "pod" | "deployment" | "namespace" | "service"
    name: str               # "payment-service-xyz"
    namespace: str | None
    last_mentioned_turn: int

class ResolutionHint(TypedDict):
    entity: Entity
    confidence: float       # 0.0–1.0
    reason: str             # "pronoun_this_pod" | "most_recent_failure" | "explicit_name"

class Fact(TypedDict):
    subject: str            # e.g. "payment-service-xyz"
    subject_type: str       # "pod" | "deployment" | "namespace"
    key: str                # e.g. "status", "memory_request", "root_cause"
    value: str              # e.g. "CrashLoopBackOff", "512Mi"
    source: str             # tool that produced this, e.g. "ocp-mcp:pods_get"
    turn: int               # which conversation turn discovered this
```

**Not stored:** scalar `entities.focus_pod` / `focus_namespace`. Use `primary_subject()` accessor returning `active_subjects[0]` when a single primary subject is needed.

### Run scope — reset each user message

| Field | Type | Purpose |
|-------|------|---------|
| `current_question` | `str` | The user's message this turn |
| `resolution_hints` | `list[ResolutionHint]` | Output of `resolve_references` (hints, not truth) |
| `resolution_confidence` | `float` | Max confidence across hints |
| `selected_tools` | `list[ToolSchema]` | Output of `select_tools` |
| `pending_tool_calls` | `list` | Tool calls awaiting execution |
| `evidence_this_turn` | `list` | Tool results collected this turn (full payloads; not checkpointed long-term) |
| `iteration_count` | `int` | Tool-call rounds used this turn |
| `status` | `str` | `"gathering"` \| `"answering"` \| `"clarifying"` \| `"done"` |
| `final_answer` | `str \| None` | Formatted response before save |

### Memory limits

| Limit | Default | Behavior |
|-------|---------|----------|
| `messages_recent` max turns | 20 | When exceeded, oldest turns dropped; Phase 2 will compress into `messages_summary` |
| Raw tool payloads in messages | Not stored | Tool results summarized in messages; full payload only in `evidence_this_turn` for current run |
| `active_subjects` max | 10 | Oldest subject dropped when exceeded |
| `facts` max per subject | 20 | Oldest facts for that subject pruned |

Phase 1 does not implement LLM summarization — `messages_summary` field is reserved. When `messages_recent` limit is hit, truncate with a log warning.

### Why both scopes?

- **Session scope** answers: *"What were we talking about?"* — enables "this pod" and multi-subject comparisons on later turns.
- **Run scope** answers: *"What are we doing right now for this one question?"* — keeps each turn's tool loop clean.

---

## 6.1 FactExtractor

`save_session` delegates all `facts` and `active_subjects` updates to `FactExtractor`. Graph nodes never write facts inline.

### Contract

```python
class FactExtractor:
    """Rules-first extractor; optional LLM enrichment in Phase 2."""

    def extract_facts(
        self,
        tool_results: list[ToolResult],
        existing_facts: list[Fact],
    ) -> list[Fact]: ...

    def extract_subjects(
        self,
        tool_results: list[ToolResult],
        resolution_hints: list[ResolutionHint],
        current_subjects: list[Entity],
    ) -> list[Entity]: ...
```

### Phase 1 extraction rules

| Tool / condition | Extracted |
|------------------|-----------|
| `pods_list` / `pods_get` with failing status | Subject pushed to front of `active_subjects` |
| `pods_get` `containers.resources` | Facts `{memory_request}`, `{memory_limit}` |
| `events_list` | Fact `{event: <reason>}` |
| `resolution_hints` with `confidence >= 0.9` | Subject from hint pushed/updated in `active_subjects` |
| All facts | Deduplicate by `(subject, key)` — newer turn wins |

---

## 6.2 Session Identity and Storage

### Thread ID composition

```
thread_id = "{user_id}:{conversation_id}"
```

| Component | Source | Phase |
|-----------|--------|-------|
| `user_id` | Auth token (Phase 1.5) or `"anonymous"` | Phase 1 default |
| `conversation_id` | Client-generated UUID per chat thread | Phase 1 |

Phase 1: single engineer per deployment uses `anonymous:<uuid>`. Phase 1.5 OAuth provides real `user_id`; sessions are isolated per user.

### SessionStore interface

Graph nodes depend on this interface — not on LangGraph or SQLite directly.

```python
class SessionStore(Protocol):
    async def load(self, thread_id: str) -> AgentState | None: ...
    async def save(self, thread_id: str, state: AgentState) -> None: ...
```

| Implementation | When | Backend |
|----------------|------|---------|
| `LangGraphCheckpointerStore` | Phase 1 (dev / single replica) | SQLite via LangGraph checkpointer |
| `PostgresCheckpointerStore` | Production HA | Postgres |
| `RedisCheckpointerStore` | Production HA (alternative) | Redis |

Swap backend by changing DI config — graph nodes unchanged.

### Checkpoint migration

On every `load_session`:

1. Load raw checkpoint via `SessionStore`
2. If `schema_version < CURRENT_VERSION`, run `migrate_state(old) → new`
3. Save migrated state back if migration occurred

---

## 7. Multi-Turn Example

Concrete walkthrough using the scenario discussed in design sessions.

### Turn 1 — "Which pod has failed?"

```text
load_session
  → New session; schema_version=1, active_subjects=[], facts=[]
  → turn_count = 1

resolve_references
  → No prior subjects; question is broad
  → resolution_hints = [], resolution_confidence = 1.0 (no ambiguity)

select_tools
  → selected_tools = [ocp-mcp:pods_list, ocp-mcp:events_list, ...] scoped to WATCH_NAMESPACES

agent_think
  → "I need pods and events in app-backend"
  → tool_calls: [ocp-mcp:pods_list, ocp-mcp:events_list]

run_tools
  → pods_list → payment-service-xyz status CrashLoopBackOff
  → events_list → BackOff limit exceeded

agent_think
  → Enough evidence to answer

format_answer
  → "payment-service-xyz in app-backend is in CrashLoopBackOff.
     Events show back-off limit exceeded."

save_session
  → FactExtractor:
      active_subjects = [{type: pod, name: payment-service-xyz, namespace: app-backend, turn: 1}]
      facts += {status: CrashLoopBackOff}, {event: BackOff limit exceeded}
  → messages_recent += [user Q1, assistant A1]
  → CHECKPOINT saved (thread_id = anonymous:conv-abc)
```

### Turn 2 — "What was the allocated memory to this pod?"

```text
load_session
  → Restores active_subjects[0] = payment-service-xyz, facts, messages_recent
  → turn_count = 2

resolve_references
  → "this pod" → hint: payment-service-xyz, confidence 0.9, reason: pronoun_this_pod
  → resolution_confidence = 0.9

select_tools
  → selected_tools = [ocp-mcp:pods_get, ...]

agent_think
  → tool_calls: [ocp-mcp:pods_get(name=payment-service-xyz, ns=app-backend)]

run_tools
  → pods_get → memory request 512Mi, limit 1Gi

format_answer
  → "payment-service-xyz has memory request 512Mi and limit 1Gi."

save_session
  → FactExtractor: facts += {memory_request: 512Mi}, {memory_limit: 1Gi}
  → active_subjects unchanged (payment-service-xyz still at front)
  → messages_recent += [user Q2, assistant A2]
  → CHECKPOINT updated
```

### Turn 3 — Ambiguity: "Check the other failing pod"

```text
load_session
  → facts include two failed pods: payment-service-xyz, redis-abc
  → active_subjects = [payment-service-xyz, redis-abc, ...]

resolve_references
  → "the other failing pod" → two hints: redis-abc (0.5), cache-def (0.4)
  → resolution_confidence = 0.5  (< threshold 0.6)

format_answer  (clarification path — skipped select_tools and agent_think)
  → "I see two failing pods: redis-abc and cache-def. Which one should I check?"

save_session
  → messages_recent += [user Q3, clarification A3]
  → No new facts (no tools called)
```

**Key points:**

- Turn 2 used `resolution_hints` with confidence 0.9 — not a hard-coded `focus_pod` field.
- Turn 3 shows the clarification path when confidence is low — no wrong-pod tool calls.
- `FactExtractor` is the single writer of `facts` and `active_subjects`.

---

## 8. Tool Provider Contract

The graph never imports MCP client code directly. All tools go through providers.

### Interface

```python
class ToolProvider(Protocol):
    name: str
    """Short identifier used as namespace prefix, e.g. 'ocp-mcp'."""

    async def list_tools(self) -> list[ToolSchema]:
        """Return tools this provider exposes."""

    async def call_tool(self, name: str, args: dict) -> ToolResult:
        """Execute one tool. Name is unqualified (without namespace prefix)."""
```

### Namespaced tool IDs

When providers are merged, each tool gets a qualified ID:

| Provider | Raw tool | Namespaced ID |
|----------|----------|---------------|
| `ocp-mcp` | `pods_list` | `ocp-mcp:pods_list` |
| `ocp-mcp` | `pods_get` | `ocp-mcp:pods_get` |
| `prometheus` (Phase 2) | `query` | `prometheus:query` |

The LLM sees namespaced IDs. `run_tools` splits on `:` and routes to the correct provider.

### How to add a new MCP (checklist)

1. Create `app/tools/providers/<name>.py` implementing `ToolProvider`
2. Register in config: `TOOL_PROVIDERS=ocp-mcp,prometheus`
3. Add `PolicyRule` entries for the new provider's tools (read / write / exec category)
4. Extend `ToolSelector` filters if provider needs custom scoping
5. **Done** — no graph node changes

### Phase 1 provider

| Provider | Wraps | Source |
|----------|-------|--------|
| `OCPMCPProvider` | `app/tools/mcp_client.py` | openshift-mcp-server (Red Hat) |

---

## 9. Policy Engine

The policy engine sits in Layer 2. It replaces the flat allowlist in [architecture.md](architecture.md) with a structured, default-deny model.

### Default deny

**Unknown tools are blocked in all phases.** A tool is allowed only if a matching `PolicyRule` exists in config. Blocked attempts are logged with tool name, provider, and `thread_id`.

### Tool categories

| Category | Phase 1 | Phase 3 |
|----------|---------|---------|
| `read` | Allowed | Allowed |
| `diagnostic` | Allowed | Allowed |
| `write` | Blocked | Allowed after approval |
| `exec` | Blocked | Allowed after approval |

### Policy rule shape

```python
class PolicyRule(TypedDict):
    provider: str           # "ocp-mcp" or "*"
    tool: str               # "pods_list" or "*"
    category: str           # "read" | "diagnostic" | "write" | "exec"
    scope: str              # "cluster" | "namespace" | "deny"
    namespaces: list[str]   # Phase 2 RBAC: allowed namespaces; empty = WATCH_NAMESPACES
```

Phase 1 config is a small explicit allowlist expressed as `PolicyRule` entries — not bare string matching.

### Phase 1 rules (read-only)

| PolicyRule (provider, tool, category) | Effect |
|---------------------------------------|--------|
| `ocp-mcp`, `pods_list`, `read` | Allow |
| `ocp-mcp`, `pods_get`, `read` | Allow |
| `ocp-mcp`, `pods_log`, `read` | Allow |
| `ocp-mcp`, `events_list`, `read` | Allow |
| `ocp-mcp`, `resources_list`, `read` | Allow |
| `ocp-mcp`, `resources_get`, `read` | Allow |
| `ocp-mcp`, `namespaces_list`, `read` | Allow |
| `ocp-mcp`, `projects_list`, `read` | Allow |
| `ocp-mcp`, `nodes_top`, `diagnostic` | Allow |
| `ocp-mcp`, `pods_delete`, `write` | Deny |
| `ocp-mcp`, `pods_exec`, `exec` | Deny |
| `ocp-mcp`, `pods_run`, `exec` | Deny |
| `ocp-mcp`, `resources_create_or_update`, `write` | Deny |
| Any unknown tool | **Deny** (default) |

Policy is enforced in `run_tools` **before** every call — even if the LLM requests a blocked tool.

### Phase 2 RBAC hook

`run_tools` checks `PolicyRule.namespaces` and per-user allowed namespaces (from auth token, Phase 1.5) against the namespace argument in the tool call. Namespace outside scope → blocked and logged. No graph changes required.

### Phase 3 extension

- Add `write` and `exec` category rules for approved remediation tools
- Route mutating tool calls through `approval_gate` node (see Section 12)
- Log every approved execution to audit trail (Phase 1.5 / 3)

---

## 10. File Layout

Agent and tool code evolves from the structure in [architecture.md](architecture.md):

```
app/agent/
├── graph.py                  # LangGraph builder; phase-aware compilation
├── state.py                  # AgentState, Fact, Entity, Message, ResolutionHint models
├── orchestrator.py           # Thin wrapper: run_investigation(thread_id, message)
├── session_store.py          # SessionStore protocol + LangGraph checkpointer adapter
├── fact_extractor.py         # Rules-first FactExtractor
├── checkpointer.py           # Checkpointer backend config (SQLite / Postgres)
├── prompts.py                # Per-node prompt templates
└── nodes/
    ├── load_session.py
    ├── resolve_references.py
    ├── select_tools.py       # 7th core node
    ├── agent_think.py
    ├── run_tools.py
    ├── format_answer.py
    └── save_session.py

app/tools/
├── registry.py               # Merges providers; resolves namespaced tool IDs
├── tool_selector.py          # ToolSelector (Layer 2)
├── policy.py                 # Tool policy engine (default deny)
├── policy_rules.py           # Structured PolicyRule config
├── mcp_client.py             # Low-level MCP HTTP client (unchanged)
├── tool_allowlist.py         # Phase 1 rules (feeds policy_rules.py)
└── providers/
    └── ocp_mcp.py            # OCPMCPProvider
```

**Unchanged** (outside the graph):

- `app/scanner/` — health dashboard
- `app/connection/` — OCP API auth
- `web/` — UI
- `deploy/` — in-cluster and external topologies

---

## 11. API and Streaming

### Chat endpoint

| Item | Detail |
|------|--------|
| Endpoint | `POST /api/chat` (SSE stream) — same as [architecture.md](architecture.md) |
| `conversation_id` | Client-generated UUID per chat thread |
| `user_id` | From auth token (Phase 1.5) or `"anonymous"` (Phase 1 default) |
| `thread_id` | Server-composed `"{user_id}:{conversation_id}"` — passed to LangGraph as `configurable.thread_id` |
| Invocation | `graph.astream(state, config={"configurable": {"thread_id": thread_id}})` |

### SSE event types

Events are emitted as the graph moves through nodes:

| Event | When | Payload |
|-------|------|---------|
| `thinking` | `agent_think` starts | Optional reasoning snippet |
| `tool_call` | `run_tools` executes | Tool name, args (redacted) |
| `evidence` | `run_tools` completes | Summarized tool result |
| `clarification` | `format_answer` on low-confidence resolution | Disambiguation question + candidate subjects |
| `answer` | `format_answer` completes | Final text + structured finding |
| `error` | Any node fails | Error message (no secrets) |

The UI renders these progressively — the user sees tools being called before the final answer, same UX as the sequence diagram in [architecture.md](architecture.md).

---

## 12. Future Nodes (Phase 3 Preview)

When `AGENT_PHASE=3` is enabled, three nodes are compiled into the graph between `agent_think` and `format_answer`. They are **not present** in Phase 1 builds.

```mermaid
flowchart LR
    agentThink[agent_think] --> approvalGate[approval_gate]
    approvalGate -->|"approved"| executeRemediation[execute_remediation]
    approvalGate -->|"denied"| formatAnswer[format_answer]
    executeRemediation --> verifyOutcome[verify_outcome]
    verifyOutcome -->|"fixed"| formatAnswer
    verifyOutcome -->|"still_broken"| agentThink
```

| Node | Job |
|------|-----|
| `approval_gate` | LangGraph `interrupt` — pauses graph, UI shows suggested remediation, user approves or denies |
| `execute_remediation` | Calls write/exec tools via policy-approved providers |
| `verify_outcome` | Re-runs read tools; compares against pre-remediation facts; routes to `agent_think` if still broken |

`verify_outcome` stores pre-remediation facts before `execute_remediation` and compares pod/deployment status after execution. If still broken, investigation resumes at `agent_think` with new evidence — not a dead-end answer.

Session state from Phase 1 (`active_subjects`, `facts`, `messages_recent`) is reused unchanged. Phase 3 adds nodes and policy categories — not a new agent.

### Phase roadmap

| Phase | What you add | What stays the same |
|-------|-------------|---------------------|
| **1** (now) | 7 core nodes, OCP MCP provider, read policy, SQLite SessionStore | Graph core, state schema, provider interface, FactExtractor |
| **2** | Prometheus provider, RBAC in policy, LLM message summarization | All 7 core nodes |
| **3** | Approval, execute, verify nodes; write/exec policy | Session state, provider interface, core 7 nodes |
| **4** | ACM hub provider | Everything above |

---

## 13. What We Are NOT Building (Phase 1)

Explicit non-goals to prevent scope creep in the agent layer:

| Not building | Why |
|--------------|-----|
| Scalar `focus_pod` fields | Replaced by `active_subjects` stack — supports multi-subject conversations |
| Unbounded message history in checkpoints | `messages_recent` + `messages_summary` with limits |
| Inline fact extraction in nodes | Centralized in `FactExtractor` |
| Implicit tool loop in orchestrator | Replaced by explicit 7-node graph |
| MCP logic inside graph nodes | Providers + registry keep graph clean |
| Dashboard logic in the agent | Health scanner stays separate per [architecture.md](architecture.md) |
| Tool execution in Phase 1 | Policy blocks write/exec; suggested `oc` commands only |
| LLM message summarization | Field reserved; truncation only in Phase 1 |
| Multi-tenant session sharing | One deployment per customer; `thread_id` scoped per user |

---

## 14. Design Risks Addressed

Pre-implementation checklist mapping original design risks to hardening decisions in this document.

| Risk | Hardening decision | Section |
|------|-------------------|---------|
| Single `focus_pod` breaks multi-subject chats | `active_subjects[]` stack (most recent first) | 6 |
| Checkpoint grows without bound | `messages_recent` limit, no raw tool payloads in messages, fact pruning | 6 |
| State shape change breaks live sessions | `schema_version` + `migrate_state()` on load | 6, 6.2 |
| Wrong pod resolved silently | `ResolutionHint` with confidence; clarify below 0.6 | 5, 6 |
| Inconsistent facts across turns | `FactExtractor` contract; single writer in `save_session` | 6.1 |
| Tool schema exceeds LLM limits with multiple MCPs | `select_tools` node + `ToolSelector` | 5, 3 |
| New MCP tool bypasses security | Default deny; structured `PolicyRule` | 9 |
| LangGraph lock-in prevents storage swap | `SessionStore` interface over checkpointer | 6.2 |
| Session hijack via guessed `session_id` | `thread_id = "{user_id}:{conversation_id}"` | 6.2, 11 |
| Phase 3 verify is a dead-end | `verify_outcome` routes to `agent_think` when still broken | 12 |

---

## Quick Reference

```mermaid
flowchart LR
    User[User] --> UI[WebUI]
    UI --> API["FastAPI /api/chat"]
    API --> Graph[InvestigationGraph]
    Graph --> SessionStore[SessionStore]
    SessionStore --> SQLite[(SQLite Phase1)]
    Graph --> Selector[ToolSelector]
    Graph --> Router[ToolRouter]
    Router --> MCP[OCPMCPProvider]
    MCP --> OCP[OCP API via openshift-mcp-server]
    Graph --> LLM[LLM Provider]
```

**Remember:**

1. **Graph** = how the agent thinks (7 core nodes; stable for tools)
2. **Session** = what the agent remembers (`thread_id`, `active_subjects`, `facts`, `messages_recent`)
3. **Providers** = where tools come from (you extend here)
4. **FactExtractor** = single writer of durable memory (facts + subjects)
5. **Hints not truth** = resolve with confidence; clarify when unsure
