# Phase 9 — Manual test steps

## Prerequisites

1. Phase 8 passing criteria met.
2. `docker compose --profile ocp up -d` (or local MCP + agent).
3. `oc login` to Developer Sandbox; namespace `sanicetve1-dev` in `WATCH_NAMESPACES`.

```bash
TOOL_PROVIDERS=ocp-mcp
FACT_EXTRACTOR_PROFILE=ocp
WATCH_NAMESPACES=sanicetve1-dev
MCP_SERVER_URL=http://host.docker.internal:8080
```

## M1 — Regression

```powershell
.\.venv\Scripts\python -m pytest tests -q
```

Expected: **110 passed**.

## M2 — Healthy namespace (sandbox)

1. Open dev UI (`http://localhost:8000`).
2. Ask: **"list pods in sanicetve1-dev"**
3. Wait for answer.

**Expected:**

- Phase 8 sections: Finding, Evidence, Assessment, Suggested next steps, Risk.
- `## Suggested next steps` includes:
  - `Playbook (build_pod_completed):` — Completed build pod is normal.
  - `Playbook (healthy_no_failure):` — optional verification steps.

## M3 — Failing pod (when available)

If a pod enters `CrashLoopBackOff` or `ImagePullBackOff`:

1. Ask: **"which pod has failed in sanicetve1-dev?"**
2. Check Suggested next steps.

**Expected:**

- `Playbook (crash_loop_backoff)` or `Playbook (image_pull_backoff)`.
- Suggested tools: `pods_log`, `events_list`, `pods_get` (CrashLoop case).

## M4 — UI test runner

1. Dev UI → **Tests** tab → **Run all**.
2. Confirm **110 passed** matches CLI.

## M5 — Math mode unchanged (optional)

Set `TOOL_PROVIDERS=mock-math`, restart agent, ask "what is 5 plus 3?".

**Expected:** Answer `8` with no playbook text.
