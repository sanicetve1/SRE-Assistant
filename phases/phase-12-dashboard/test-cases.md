# Phase 12 — Test cases

## TC-130 — Failing pod detected

**Given** namespace pods include `ImagePullBackOff`  
**When** `HealthScanner.run()`  
**Then** `{namespace}:pods` check is `fail` with pod name in details

## TC-131 — Platform RBAC graceful degradation

**Given** clusteroperators/nodes/clusterversions return 403  
**When** scanner runs  
**Then** platform checks are `no_access`, report still returns 200

## TC-132 — Platform checks pass with RBAC

**Given** fake client allows platform APIs  
**When** scanner runs  
**Then** operators, nodes, version checks are `pass`

## TC-133 — Deployment replica mismatch

**Given** deployment ready < desired replicas  
**When** scanner runs  
**Then** `{namespace}:deployments` is `fail`

## TC-134 — Connection unavailable

**Given** `build_client()` raises `ClusterUnavailableError`  
**When** scanner runs  
**Then** single `unavailable` connection check

## TC-135 — GET /api/health

**Given** scanner stubbed with fake cluster  
**When** `GET /api/health`  
**Then** JSON includes checks and summary counts

## TC-136 — GET /api/connection/status

**When** `GET /api/connection/status`  
**Then** returns mode, reachable, message

## TC-137 — Pod table normalization (regression)

**Given** MCP kubectl table text  
**When** `_normalize_structured_output`  
**Then** returns JSON List with pod items
