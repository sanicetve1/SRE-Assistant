# Phase 11 — Test cases

## TC-118 — CrashLoop command generation

**Given** pods_list evidence with CrashLoopBackOff pod  
**When** `build_suggested_actions(state)`  
**Then** commands include `oc logs` and `oc get events` for correct namespace/pod

## TC-119 — Math profile empty

**Given** math profile and tool evidence  
**When** `build_suggested_actions(state)`  
**Then** returns `[]`

## TC-120 — Active subject fallback

**Given** Running pod in active_subjects, no symptom  
**When** `build_suggested_actions(state)`  
**Then** commands reference pod name from subject

## TC-121 — format_answer populates actions

**Given** OCP investigation with failing pod evidence  
**When** `format_answer` completes  
**Then** `state["suggested_actions"]` is non-empty

## TC-122 — Clarification clears actions

**Given** clarifying status  
**When** `format_answer` runs  
**Then** `suggested_actions` is `[]`

## TC-123 — SSE answer payload

**Given** state with `suggested_actions` after format_answer  
**When** `events_from_update("format_answer", ...)`  
**Then** answer event includes `suggested_actions` array

## TC-124 — Graph format_answer update

**Given** OCP graph with pods_list + answer  
**When** streaming `format_answer` node update  
**Then** `suggested_actions` contains `redis-abc` in a command

## TC-125 — JSON chat API

**Given** `run_turn` returns state with suggested_actions  
**When** `POST /api/chat`  
**Then** response JSON includes `suggested_actions`

## TC-126 — All actions read-only

**When** any action is generated  
**Then** `risk == "read-only"`
