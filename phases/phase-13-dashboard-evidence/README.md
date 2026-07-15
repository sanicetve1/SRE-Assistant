# Phase 13 — Dashboard evidence layer

> **Depends on:** Phase 12 (app flow cards + cluster tab)
> **Unlocks:** Phase 14 (change & traffic layer)

## Goal

Turn each failing/warning app hop into **actionable facts** — pod names, event messages,
restart counts, and copy-paste `oc` commands — without invoking the agent.

## In scope

| Component | File | Notes |
|-----------|------|-------|
| Schemas | `app/schemas/apps.py` | `FlowEvidenceItem`, `FlowCommand` on `AppFlowHop`; `insight` on `AppFlowReport` |
| OC command builders | `app/scanner/oc_commands.py` | Read-only `oc` strings per hop (dashboard) |
| Hop evidence | `app/scanner/hop_evidence.py` | Extract evidence + commands from K8s objects |
| App flow scanner | `app/scanner/app_flows.py` | `list_events`; attach evidence/commands; rule-based insight |
| API | `app/web/server.py` | `GET /api/apps/flows?filter=all\|failing\|routes\|demo` |
| Dashboard UI | `app/web/static/index.html` | Expand fail/warn hops, copy buttons, filter bar, insight line |
| Tests | `tests/phase13/` | TC-138–TC-145 |

## Filter modes

| Filter | Shows |
|--------|-------|
| `all` | Every discovered app (default) |
| `failing` | `overall_status` is `fail` or `warn` |
| `routes` | Apps with an external Route |
| `demo` | Apps labeled `demo.ocp-agent.io/scenario` or `demo.ocp-agent.io/suite` |

## Gate demo

1. Open **Dashboard → Apps**
2. Select **Failing** filter — see `flow-broken`, not `flow-healthy`
3. Expand **Pods** on `flow-broken` — pod names, `CreateContainerConfigError`, event snippet
4. Click **Copy** on `oc describe pod …` — command on clipboard
5. Card shows insight: e.g. *Likely cause: missing ConfigMap key*

## Tests

```powershell
python -m pytest tests/phase13/ tests/phase12/ -q
python -m pytest tests -q
```
