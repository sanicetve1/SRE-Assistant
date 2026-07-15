# Phase 10 — Test cases

## TC-110 — tools_run_this_turn

**Given** evidence with `ocp-mcp:pods_list` ok and failed `events_list`  
**When** `tools_run_this_turn(evidence)`  
**Then** returns `{"pods_list"}` only

## TC-111 — pending_playbook_tools after pods_list

**Given** CrashLoop symptom facts and only `pods_list` evidence  
**When** `pending_playbook_tools(facts, evidence)`  
**Then** includes `pods_log` and `events_list`, excludes `pods_list`

## TC-112 — pending empty when playbook tools complete

**Given** CrashLoop facts and evidence for pods_list, pods_log, events_list, pods_get  
**When** `pending_playbook_tools(...)`  
**Then** returns empty list

## TC-113 — format_playbook_hint_block

**Given** OCP profile, `pods_list` evidence with failing pod JSON  
**When** `format_playbook_hint_block(state)`  
**Then** block contains `crash_loop_backoff`, `pods_log`, and "Do NOT produce a final answer"

## TC-114 — math profile no hints

**Given** math profile and tool evidence  
**When** `format_playbook_hint_block(state)`  
**Then** returns `None`

## TC-115 — OCP prompt multi-tool rules

**When** `get_system_prompt()` under OCP profile  
**Then** contains "Investigation depth" and playbook hints instruction

## TC-116 — graph two-tool gate

**Given** FakeLLM scripted: pods_list → events_list → answer  
**When** graph handles "Is anything unhealthy in app-backend?"  
**Then** FakeMCP receives 2 calls; LLM invoked 3 times

## TC-117 — second think sees playbook hints

**Given** same graph run as TC-116  
**When** inspecting `captured_prompts[1]`  
**Then** SystemMessage contains "Active investigation playbooks" and `crash_loop_backoff`
