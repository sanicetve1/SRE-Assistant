# Phase 10 — Proactive multi-tool investigation

> **Depends on:** Phase 9 (playbooks) — PASSED 2026-07-15
> **Unlocks:** Phase 11 (copy-paste `oc` commands)

## Goal

For health and failure questions, the agent **chains multiple read-only tools**
before producing the Phase 8 report — without new graph nodes.

The LLM sees:

1. **Prompt rules** — do not stop after `pods_list` when symptoms warrant depth
2. **Playbook hints** — after turn-1 tool evidence, `agent_think` gets matched
   playbooks and priority `next_tools` still to run

## In scope

| Component | File | Notes |
|-----------|------|-------|
| Playbook hint builder | `app/agent/playbook_hints.py` | Pending tools from facts + evidence |
| Multi-tool prompt | `app/agent/prompts.py` | Investigation depth rules |
| Memory injection | `app/agent/nodes/agent_think.py` | `_playbook_hint_message()` |
| Tests | `tests/phase10/` | TC-110–TC-115 |

## Out of scope (deferred)

| Item | Deferred to |
|------|-------------|
| `select_tools` playbook tool filtering | Optional; not needed for gate |
| Auto-append pending tools without LLM | Phase 12 / scanner |
| Copy-paste command chips | Phase 11 |

## Modular boundaries

- **No graph changes** — same `agent_think` ↔ `run_tools` loop
- **OCP-only** — math profile unchanged
- **Phase 9 unchanged** — playbooks still merge in `format_answer`

## Gate demo (sandbox)

Ask: **"Is anything unhealthy in sanicetve1-dev?"**

**Expected UI chips:**

```
thinking → tool_call (pods_list) → evidence
thinking → tool_call (events_list) → evidence   ← multi-tool
answer (Phase 8 report + Phase 9 playbooks)
```

With test pods deployed, answer should cite `test-crashloop` and events.

## Tests

```powershell
.\.venv\Scripts\python -m pytest tests -q   # 122 passed
```

See [manual-test-steps.md](manual-test-steps.md).
