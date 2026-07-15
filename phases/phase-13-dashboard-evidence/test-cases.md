# Phase 13 — Test cases

## TC-138 — Pod hop evidence includes failure details

**Given** pods with `CreateContainerConfigError` and restart counts  
**When** `AppFlowScanner.run()`  
**Then** pods hop has `evidence` with pod name, reason, restarts, node

## TC-139 — Event evidence attached to failing hop

**Given** Warning event for failing pod (`Failed`, `Error`)  
**When** scanner builds app report  
**Then** pods or endpoints hop evidence includes truncated event message

## TC-140 — Hop commands generated for failing pods

**Given** failing pod `flow-broken-1` in namespace `sanicetve1-dev`  
**When** scanner builds pods hop  
**Then** `commands` includes `oc describe pod` and `oc logs` for that pod

## TC-141 — Rule-based insight line

**Given** `CreateContainerConfigError` and ConfigMap key event message  
**When** scanner builds `flow-broken` report  
**Then** `insight` mentions missing ConfigMap key (or container config)

## TC-142 — Filter `failing` excludes healthy apps

**Given** fake cluster with `flow-healthy` and `flow-broken`  
**When** `AppFlowScanner.run(app_filter="failing")`  
**Then** only non-pass apps returned; summary counts match

## TC-143 — Filter `routes` excludes internal-only services

**Given** service without route and app with route  
**When** `app_filter="routes"`  
**Then** only routed app included

## TC-144 — Filter `demo` uses demo labels

**Given** route with `demo.ocp-agent.io/scenario` label  
**When** `app_filter="demo"`  
**Then** demo app included; unrelated app excluded

## TC-145 — GET /api/apps/flows?filter=failing

**Given** scanner stubbed with mixed apps  
**When** `GET /api/apps/flows?filter=failing`  
**Then** JSON apps list excludes `pass` overall_status
