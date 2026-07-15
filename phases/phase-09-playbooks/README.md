# Phase 9 — Investigation playbooks

> **Depends on:** Phase 8 (structured OCP reports) — PASSED 2026-07-15
> **Unlocks:** Phase 10 (multi-tool investigation prompts)

## Goal

When evidence shows a **known symptom**, append **deterministic** next-step
guidance to the Phase 8 report — same answer every time, testable, no extra
LLM call.

## In scope

| Component | File | Notes |
|-----------|------|-------|
| Playbook registry | `app/agent/playbooks.py` | Tier 1: 5 entries; append-only catalog |
| Symptom facts | `app/agent/fact_extractor.py` | `symptom` + `severity` facts from pod status |
| Report merge | `app/agent/report_format.py` | `apply_playbook_suggestions`, `facts_for_playbooks` |
| Integration hook | `app/agent/nodes/format_answer.py` | OCP-only; math path unchanged |
| Fixtures | `tests/phase07/fake_mcp.py` | CrashLoop, ImagePull, build Completed, healthy list |
| Tests | `tests/phase09/` | TC-90–TC-97 |

## Tier 1 playbooks

| `id` | Trigger | Suggests |
|------|---------|----------|
| `crash_loop_backoff` | symptom `CrashLoopBackOff` | `pods_log`, `events_list`, `pods_get` |
| `image_pull_backoff` | symptom `ImagePullBackOff` | `pods_get`, describe guidance |
| `build_pod_completed` | phase `Completed` on build pod | explain normal; check Deployment pod |
| `app_unreachable_all_running` | all pods Running, no failures | routes/services |
| `healthy_no_failure` | no failing symptoms | route check, optional log tail |

## Modular boundaries

- **No graph changes** — same 7-node graph as Phase 8
- **No API/SSE changes** — playbook text merged into `final_answer` markdown
- **No new env vars** — active when OCP profile is active
- **Facts timing** — `facts_for_playbooks()` extracts from `evidence_this_turn`
  inside `format_answer` (before `save_session` persists facts)

## Out of scope (deferred)

| Item | Deferred to |
|------|-------------|
| Auto-chaining extra tools | Phase 10 |
| Copy-paste `oc` command chips | Phase 11 |
| Dashboard health scanner | Phase 12 |
| Tier 2 symptoms (OOMKilled, Pending, etc.) | Incremental after gate |

## Gate demo

```
T1  list pods in sanicetve1-dev
    → Phase 8 report + Playbook (build_pod_completed) + Playbook (healthy_no_failure)
```

When a CrashLoop pod exists:

```
T1  which pod has failed in <namespace>?
    → Playbook (crash_loop_backoff) in ## Suggested next steps
```

## Tests

```powershell
.\.venv\Scripts\python -m pytest tests -q   # 110 passed (93 prior + 17 phase09)
```

See [test-cases.md](test-cases.md) and [passing-criteria.md](passing-criteria.md).
