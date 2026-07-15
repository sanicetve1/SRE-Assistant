# Phase 9 — Test results

> **Date:** 2026-07-15

## Automated

- Command: `.\.venv\Scripts\python -m pytest tests -q`
- Result: **110 passed** in ~1.6s (93 prior + 17 phase09)
- Regression: Phases 1–8 unchanged

## Phase 9 breakdown

| File | Tests |
|------|-------|
| `test_playbooks_match.py` | 7 |
| `test_symptom_facts.py` | 3 |
| `test_apply_playbook_suggestions.py` | 4 |
| `test_format_answer_playbooks.py` | 2 |
| `test_graph_phase9.py` | 1 |

## Manual (sandbox)

- [ ] M2 healthy namespace — pending operator run
- [ ] M3 failing pod — pending failing workload in cluster
