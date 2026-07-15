# Phase 10 — Manual test steps

## Prerequisites

1. Phase 9 passing; test workloads deployed:

```powershell
& "D:\Projects\OCP-Agent\scripts\sandbox-test-workloads\deploy.ps1"
```

2. Agent + MCP running:

```powershell
docker compose --profile ocp up -d --build --force-recreate agent
```

3. `.env`: `TOOL_PROVIDERS=ocp-mcp`, `FACT_EXTRACTOR_PROFILE=ocp`, `WATCH_NAMESPACES=sanicetve1-dev`

## M1 — Regression

```powershell
.\.venv\Scripts\python -m pytest tests -q
```

Expected: **122 passed**.

## M2 — Multi-tool health check (primary gate)

1. Open dev UI → **New thread**
2. Ask: **"Is anything unhealthy in sanicetve1-dev?"**

**Expected progress chips:**

| Order | Event |
|-------|-------|
| 1 | thinking |
| 2 | tool_call (`pods_list`) |
| 3 | evidence |
| 4 | thinking (again) |
| 5 | tool_call (`events_list` or `pods_log`) |
| 6 | evidence |
| 7 | answer |

**Expected answer:** Phase 8 sections citing `test-crashloop` / `test-imagepull` plus Phase 9 playbook bullets.

> If only one tool runs, rephrase explicitly:  
> *"Investigate sanicetve1-dev: list pods and events before answering."*

## M3 — CrashLoop deep dive

Ask: **"Investigate test-crashloop — get logs and events before you answer."**

Expected: `pods_get` or `pods_list`, then `pods_log`, then `events_list` (2–3 tools).

## M4 — Single-tool regression (Phase 9)

Ask: **"list pods in sanicetve1-dev"**

Expected: Still works; playbooks present; may use only one tool (acceptable).

## M5 — Math mode unchanged

Switch to `mock-math` in `.env`, restart agent, ask `what is 5 plus 3?`

Expected: `8`, no playbook hints, single-turn behavior.
