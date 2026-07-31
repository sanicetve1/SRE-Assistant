# Stage 2 Plan: Startup Triage Logs and Analytics (No Implementation Yet)

## Goal
Add startup-failure triage so each failing app card can explain *why startup failed* using deterministic evidence first, then optional LLM summarization only when needed.

## Scope
- Trigger targeted evidence collection for failing apps (`fail`/`warn`).
- Collect recent pod logs and Kubernetes warning events.
- Detect and surface common startup signatures (image pull, crash loop, probe failures, OOM, config errors, mount failures, DB/network errors).
- Show concise error highlights and recommended next commands on the app card.

## Non-Goals
- Do not replace deterministic diagnosis/root-cause scoring.
- Do not run broad cluster-wide log scraping for healthy apps.
- Do not add Redis in this phase (Redis is a later cache upgrade phase).

## Proposed Backend Steps
1. Add a `startup_triage` enrichment payload on app reports.
2. Introduce bounded collectors:
   - `pods/log` tail (default 50 lines, timeout + byte cap).
   - namespace events filtered to app pods/workload.
3. Add deterministic signature matchers with confidence and evidence refs.
4. Extend suggested actions from matched signatures.
5. Add feature flags + limits:
   - `DASHBOARD_STARTUP_TRIAGE=true|false`
   - `DASHBOARD_LOG_TAIL_LINES`
   - `DASHBOARD_TRIAGE_TIMEOUT_SEC`
   - `DASHBOARD_TRIAGE_MAX_APPS_PER_SCAN`

## Proposed UI Steps
1. Add a compact "Startup triage" section in each failing app card.
2. Show top findings (1-3), confidence badge, and evidence snippets.
3. Add "show more logs" drawer (capped and scrollable).
4. Keep copy-ready commands beside each finding.

## Testing Plan
- Unit tests for each signature matcher.
- Scanner integration tests for triage payload generation.
- UI marker tests for triage rendering states:
  - no triage data
  - triage findings present
  - access denied / timeout / capped output

## Rollout
1. Ship behind flag (default off).
2. Enable in test namespace.
3. Validate performance and payload sizes.
4. Enable by default after acceptance.
