# Phase 14 — Test cases

## TC-146 — Workload change context on app report

**Given** deployment with `kubernetes.io/change-cause` and image tag  
**When** scanner runs  
**Then** `change_context` includes revision, image, change-cause text

## TC-147 — Route probe detects HTTP 500

**Given** mock probe returns 500 for 2/5 samples (`flow-degraded`)  
**When** `AppFlowScanner.run(probe_routes=True)`  
**Then** `traffic` hop is `warn` or `fail`; detail shows error count

## TC-148 — Route probe pass on healthy app

**Given** mock probe returns 200 for all samples  
**When** probe enabled  
**Then** `traffic` hop is `pass`

## TC-149 — Probe timeout graceful

**Given** probe client raises timeout  
**When** scanner runs with probe  
**Then** `traffic` hop is `unavailable`; report still returns 200

## TC-150 — Failing since heuristic

**Given** pod with `lastTransitionTime` 30m ago  
**When** app is failing  
**Then** `failing_since` or change_context includes approximate duration
