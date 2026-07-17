# Phase D01 — Contracts & fixtures

> **Status:** PASSED (2026-07-16)  
> **Depends on:** Agent Phases 1–14 (baseline)  
> **Unlocks:** D02 offline scorer  
> **Mode impact:** none (`off` only) — **zero runtime change**

## Goal

Lock the **extensible contracts** and a **golden fixture corpus** so every later phase scores the same Snapshot shape. No graph wiring.

## In scope

| Component | Target path (when built) | Notes |
|-----------|--------------------------|-------|
| Types | `app/diagnostic/types.py` | `HopId`, `HopStatus`, `InvestigationSnapshot`, `Diagnosis`, `CauseId`, `NextProbe`, `OperatorAction` |
| Catalog skeleton | `app/diagnostic/catalog/` | Registry API; empty or stub causes OK |
| Modes helper | `app/diagnostic/modes.py` | Read `DIAGNOSTIC_ENGINE_MODE` (`off` default) |
| Fixtures | `tests/diagnostic/fixtures/` | Golden **failure-shape** snapshots for regression (any app name) |
| Package | `app/diagnostic/__init__.py` | Public exports |

## Tier-1 fixtures (test corpus — not product scope)

**These apps are not what the engine is “built for.”**  
`flow-broken` / `flow-degraded` / `flow-healthy` are our **sandbox demos** that already produce known OCP failure shapes. We freeze those shapes as JSON fixtures so D02+ can prove the scorer without a live cluster.

The engine itself is **generic**: any namespace/app that has Route → Service → Endpoints → Workload → Pods. On a real cluster, Snapshot is built from MCP/scanner for **whatever app** the user investigates — same hop walk, same CauseIds (`config_key_missing`, `scaled_to_zero`, …). Fixture app names never appear in engine matching rules.

| Fixture id | Sandbox example (optional) | Failure shape under test | Expected later cause (D02) |
|------------|----------------------------|--------------------------|----------------------------|
| `flow-broken-config` | flow-broken | Missing ConfigMap/env key → CreateContainerConfigError | `config_key_missing` |
| `flow-degraded-scaled-zero` | flow-degraded | StatefulSet desired=0 → no backends | `scaled_to_zero` |
| `flow-degraded-readiness` | flow-degraded | Pods up, readiness/HTTP 500 | `readiness_failing` or `traffic_http_error` |
| `flow-healthy` | flow-healthy | All hops ok | `null` / healthy |
| `no-pods-deploy-zero` | *(generic names)* | Deployment desired=0 | `scaled_to_zero` + kind deploy |
| `image-pull` | *(generic names)* | ImagePullBackOff | `image_pull` |

Fixtures are **hand-authored** from sandbox (or anonymized prod) shapes — live cluster not required for D01/D02. Adding a new real-world failure later = new fixture + catalog entry, not a rewrite for that app.

## Out of scope

- Scoring logic
- Graph / `agent_think` changes
- Changing playbooks or suggestions

## Modular boundaries

- No imports from `app/diagnostic` into graph nodes yet
- Catalog entries may be stubs with `id` + `hop` only
- `schema_version: 1` on Snapshot and Diagnosis

## Gate demo

1. `from app.diagnostic import Diagnosis, InvestigationSnapshot` works in container  
2. Fixture files validate against schema (pytest)  
3. Full existing suite still **175+** green with mode `off`

## Tests

`tests/diagnostic/d01/` — TC-D01-01+
