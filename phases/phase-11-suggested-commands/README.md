# Phase 11 — Suggested commands (read-only actions)

> **Depends on:** Phase 10 (multi-tool investigation) — PASSED 2026-07-15
> **Unlocks:** Phase 12 (approval + remediation)

## Goal

After an OCP investigation, show **copy-paste `oc` commands** derived from
playbooks, facts, and active subjects — never executed by the agent.

## In scope

| Component | File | Notes |
|-----------|------|-------|
| `SuggestedAction` type | `app/agent/state.py` | `action`, `command`, `reason`, `risk` |
| Command generator | `app/agent/suggested_actions.py` | Rules-only from playbooks |
| Wire-up | `app/agent/nodes/format_answer.py` | Sets `state["suggested_actions"]` |
| SSE `answer` event | `app/web/events.py` | `suggested_actions[]` in payload |
| JSON API | `app/web/server.py` | `POST /api/chat` includes actions |
| UI copy buttons | `app/web/static/index.html` | Per-command Copy control |
| Tests | `tests/phase11/` | TC-118–TC-126 |

## Example commands

```bash
oc logs -n sanicetve1-dev test-crashloop --tail=50
oc describe pod -n sanicetve1-dev test-crashloop
oc get events -n sanicetve1-dev --sort-by='.lastTimestamp'
```

All actions: `risk: read-only`.

## Out of scope

- Executing commands from the agent
- Write/exec remediation (Phase 12)
- Persisting actions in session checkpoint (SSE turn only)

## Gate demo

Ask: **"which pod is failing in sanicetve1-dev?"**

Answer shows **Suggested commands** cards with Copy buttons for logs/describe/events.

## Tests

```powershell
.\.venv\Scripts\python -m pytest tests -q   # 130 passed
```
