# Phase 9 — Test cases

## TC-90 — CrashLoop playbook match

**Given** facts with `symptom=CrashLoopBackOff`, `severity=high`  
**When** `match_playbooks(facts)`  
**Then** result includes `crash_loop_backoff`

## TC-91 — ImagePull playbook match

**Given** facts with `symptom=ImagePullBackOff`  
**When** `match_playbooks(facts)`  
**Then** result includes `image_pull_backoff`

## TC-92 — Build pod playbook match

**Given** facts with Completed build pod + Running app pod  
**When** `match_playbooks(facts)`  
**Then** result includes `build_pod_completed` and `healthy_no_failure`

## TC-93 — All-running composite match

**Given** facts with only Running phases, no symptoms  
**When** `match_playbooks(facts)`  
**Then** result includes `app_unreachable_all_running` and `healthy_no_failure`

## TC-94 — Unknown facts empty match

**Given** facts with only `memory_limit`  
**When** `match_playbooks(facts)`  
**Then** result is empty

## TC-95 — Tier 1 catalog size

**When** `PLAYBOOKS` is loaded  
**Then** exactly 5 entries exist

## TC-96 — Symptom fact extraction (CrashLoop)

**Given** `CRASHLOOP_POD` tool output  
**When** `OCPFactExtractor.extract()`  
**Then** facts include `symptom=CrashLoopBackOff`, `severity=high`

## TC-97 — Symptom fact extraction (build Completed)

**Given** `HEALTHY_POD_LIST` tool output  
**When** `OCPFactExtractor.extract()`  
**Then** build pod has `phase=Completed`, `severity=info`, no symptom fact

## TC-98 — Merge into structured report

**Given** Phase 8 report with `## Suggested next steps` and CrashLoop facts  
**When** `apply_playbook_suggestions(report, facts)`  
**Then** output contains `Playbook (crash_loop_backoff)` and preserves LLM steps

## TC-99 — Math profile unchanged

**Given** math profile config and CrashLoop facts  
**When** `apply_playbook_suggestions(report, facts)`  
**Then** report is unchanged

## TC-100 — Idempotent merge

**Given** report already merged with playbook text  
**When** `apply_playbook_suggestions` runs again  
**Then** playbook block appears once

## TC-101 — format_answer integration

**Given** OCP profile, structured answer, CrashLoop facts in state  
**When** `format_answer` runs  
**Then** `final_answer` contains playbook steps

## TC-102 — Iteration fallback + playbooks

**Given** OCP profile, `final_answer=None`, evidence + symptom facts  
**When** `format_answer` runs  
**Then** fallback report includes playbook steps

## TC-103 — Graph end-to-end

**Given** FakeMCP healthy namespace + FakeLLM structured answer  
**When** full graph turn completes  
**Then** assistant message includes `Playbook (build_pod_completed)` and
`Playbook (healthy_no_failure)`
