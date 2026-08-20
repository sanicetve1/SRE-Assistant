# US-06 — Per-app knowledge base of known issues over time

**Status:** Follow-on (not v1)  
**Source:** Clarification — incident list vs knowledge base

## Story

As an SRE,  
I want incidents for a given app to accumulate into a **knowledge base of known issues for that app**,  
so that when the same failure returns days later I can see it is a repeat (e.g. this service often OOMs when `sql_timeout` appears), not a one-off green-after-heal blip.

## Why this is not US-01

US-01 **records incidents** so the event is not lost when hops go green. That is a **log of what happened**.

A **knowledge base** is a **rolled-up view per app**, for example:

- This app: 12 `oom_killed` incidents in 30 days; last seen 2026-08-10 14:03.
- Catalog pattern `sql_timeout` co-occurred in 8 of those RCAs.
- “Known issue” card: memory kill correlated with DB timeouts — link to last RCA and Kibana.

That requires history + (usually) completed RCA pattern hits, grouping, and a UI on the app. It is **not** implied by storing one incident row.

## In scope (when built)

- Per-app timeline of incidents (from US-01).
- Aggregate by kube reason and by catalog pattern (US-05) after RCA has been run.
- “Known issues for this app” panel: title, count, last seen, last incident/RCA link.
- Optional: promote a frequent pattern+reason pair to a named known issue for that app (manual or rule-based).
- Does **not** replace the global pattern catalog; catalog = how we detect lines; KB = what **this app** keeps hitting.

## Out of scope (this story)

- Auto-writing new regex from logs (unless a later story).
- LLM-generated “knowledge.”
- Fixing the application.

## Acceptance criteria (when scheduled)

1. Two OOM incidents a week apart on the same app both appear in that app’s history.
2. After RCA runs and `sql_timeout` matches, the app’s known-issue view can show that pattern with count and last seen.
3. A different app does not inherit this app’s known-issue counts.
4. v1 can ship without this panel; incident list alone is not sufficient to close this story.

## Dependency

US-01 (incidents) and US-03/US-05 (RCA + patterns) should exist first so the KB has kube reasons **and** log-pattern evidence to roll up.
