# Phase 15 — Test cases

## TC-151 — Shared node correlation

**Given** two failing apps with pods on same node  
**When** `ClusterInsightScanner.run()`  
**Then** insight `shared_node` lists node and affected apps

## TC-152 — Same failure reason correlation

**Given** two apps with `CreateContainerConfigError` pods  
**When** insights run  
**Then** insight groups apps by container reason

## TC-153 — Namespace event spike

**Given** 10+ Warning events in last hour with same reason  
**When** insights run  
**Then** `event_spike` insight with reason and count

## TC-154 — Apps at risk rollup

**Given** mixed pass/fail apps from app flows  
**When** insights run  
**Then** `apps_at_risk` lists fail/warn apps sorted by severity

## TC-155 — GET /api/cluster/insights

**When** `GET /api/cluster/insights`  
**Then** JSON includes `insights[]` with id, severity, summary, detail

## TC-156 — RBAC graceful

**Given** nodes API denied  
**When** insights run  
**Then** node-based insights omitted or `no_access`; namespace insights still work
