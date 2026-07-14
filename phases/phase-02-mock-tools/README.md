# Phase 2 — Mock tools, policy, and the tool pipeline

> **Depends on:** Phase 1 (session foundation) — PASSED 2026-07-14
> **Unlocks:** Phase 3 (LLM wiring: `agent_think` + `format_answer`)

## Goal

Prove the entire tool pipeline — provider → registry → policy → `select_tools` → `run_tools` → evidence — with mock math tools, **before** any LLM or cluster is involved. Also ship a browser-based dev UI so tests and behavior can be validated visually instead of via the command line.

## In scope

| Component | File | Notes |
|-----------|------|-------|
| Tool contracts | `app/tools/base.py` | `ToolProvider` protocol, `ToolSchema`, `ToolResult` |
| Mock provider | `app/tools/providers/mock_math.py` | `add`, `subtract` (category `read`) |
| Registry | `app/tools/registry.py` | Namespaced IDs (`mock-math:add`), provider dispatch |
| Policy rules | `app/tools/policy_rules.py` | `PolicyRule` shape, Phase 2 allow-list |
| Policy engine | `app/tools/policy.py` | **Default deny**; category gating; denial logging |
| Tool selector | `app/tools/tool_selector.py` | Policy-filtered pass-through (intent filtering in Phase 4+) |
| `select_tools` node | `app/agent/nodes/select_tools.py` | Fills `state.selected_tools` |
| `parse_command` node | `app/agent/nodes/parse_command.py` | **Temporary stand-in for `agent_think`** — deterministic regex parser ("add 5 3", "5 + 3") |
| `run_tools` node | `app/agent/nodes/run_tools.py` | Policy check per call, evidence append, error containment |
| Graph wiring | `app/agent/graph.py` | `load_session → select_tools → parse_command → run_tools → save_session` |
| Dev UI | `app/web/server.py`, `app/web/static/index.html` | Chat + state inspector + tools list + test runner |

## Out of scope

- LLM anywhere (Phase 3). `parse_command` is deleted/replaced when `agent_think` arrives.
- `resolve_references`, FactExtractor (Phase 4).
- Clarification path (Phase 5).
- The production SSE API (Phase 6). **The dev UI is a validation harness only.**
- OCP MCP provider (Phase 7).

## The dev UI

`http://localhost:8000` (served by the Docker container) provides:

- **Chat panel** — send messages per thread; math commands execute tools, other messages echo.
- **State tab** — live view of the persisted `AgentState` (turn_count, messages_recent, facts).
- **Tools tab** — registered tools with their policy verdict (allowed/denied) and category.
- **Tests tab** — run the pytest suite (all / phase01 / phase02) in the container and see colored pass/fail output in the browser.

This directly addresses the "cannot validate via command line" pain point. It stays useful for every later phase.

## Behavior contract

| Input | Result |
|-------|--------|
| `add 5 3` | `mock-math:add` executes → "add(5, 3) = 8" |
| `subtract 10 4` | `mock-math:subtract` executes → "subtract(10, 4) = 6" |
| `7 + 2`, `9-4` | Infix forms also parse |
| `which pod has failed?` | No tool call; echoed (Phase 1 behavior preserved) |
| Tool with no policy rule | Blocked by `run_tools`, denial recorded in evidence and answer |

## Run it

```powershell
# Local venv
.\.venv\Scripts\python -m pytest tests -q
.\.venv\Scripts\python -m uvicorn app.web.server:app --port 8000

# Docker (recommended)
docker compose up -d --build
# then open http://localhost:8000
```
