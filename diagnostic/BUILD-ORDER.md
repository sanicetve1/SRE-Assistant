# Diagnostic Engine — Build Order

```mermaid
flowchart LR
  D01[D01 Contracts]
  D02[D02 Offline scorer]
  D03[D03 Shadow mode]
  D04[D04 Engine gather]
  D05[D05 Verdict binding]
  D06[D06 Dashboard seed]
  D07[D07 Catalog harden]

  D01 --> D02 --> D03 --> D04 --> D05
  D03 --> D06
  D05 --> D06
  D05 --> D07
  D06 --> D07
```

## Dependency rules

1. **Never enable `full` in shared/demo env until D05 gate passes.**
2. **D03 must prove shadow parity** (answers unchanged) before D04.
3. **D06 can start after D03** (seed helps shadow metrics) but **binding (D05) should land before calling seed “done.”**
4. Agent Phases 15+ (cluster insights) stay independent; engine may **consume** insights later as Snapshot fields.

## Phase gates

| Phase | Requires | Gate to proceed | Default mode after gate |
|-------|----------|-----------------|-------------------------|
| **D01** | Phases 1–14 baseline | Types importable; fixture JSON schema validates | `off` |
| **D02** | D01 | All Tier-1 fixtures → expected `root_cause` | `off` |
| **D03** | D02 + graph hook | Shadow on: diagnosis set; golden chat answers unchanged | `shadow` in dev optional |
| **D04** | D03 | Investigate incomplete → forced probe; iteration still capped | `gather` opt-in |
| **D05** | D04 | `full`: suggestions match cause; fallback when inconclusive | `full` opt-in |
| **D06** | D03+ | Dashboard investigate uses hop seed; chat-only path OK | keep prior mode |
| **D07** | D05 | Neighbor events excluded; catalog ≥ 12 causes tested | keep prior mode |

## Risk controls

| Risk | Mitigation |
|------|------------|
| Regress chat/math | Engine skipped unless OCP + investigate heuristics |
| Wrong cause in `full` | Confidence floor + fallback to playbooks |
| Infinite probe loop | Max probes per turn; reuse `MAX_TOOL_ITERATIONS` |
| Duplicate logic vs playbooks | D05 migrates playbook actions into catalog; playbooks remain fallback |
| Dashboard/API break | D06 only reads AppFlow shapes; no API contract change required |

## Future enhancements (D08+)

Documented here so v1 stays thin. **Do not start until D05+ stable.**

| ID | Name | Intent |
|----|------|--------|
| **D08** | Probe adapters | metrics / nodes_top / optional OpenShift MCP toolsets |
| **D09** | Remediation text RAG | KB by CauseId after verdict |
| **D10** | Verify loop | Re-diagnose after approved write |
| **D11** | Cluster-scope snapshots | Insights / shared-node correlation → Snapshot hints |

## Reasoning system (R0+) — Fact → Finding → Contract

See [REASONING-SYSTEM-DRAFT.md](REASONING-SYSTEM-DRAFT.md). Gated by `DIAGNOSTIC_REASONING=off|shadow|on` (default **off**).

| ID | Name | Status |
|----|------|--------|
| **R0** | Finding compilers + symptom family | implemented |
| **R1** | Hypothesis contracts for route_http_503 pack | implemented |
| **R2** | Decision policy + `diagnose()` wire | implemented |
| **R3** | Dashboard surfaces (Reasoner badge, also-consider, supporting why) | implemented |
| **R4** | Information-gain deepen planner | implemented |
| **R5** | Second pack `pod_crash_or_pull` parity hardening | implemented |

## Relationship to agent `phases/`

| Agent track | Diagnostic track |
|-------------|------------------|
| Phases 1–14 | **Prerequisite** (do not fork) |
| Phase 15 cluster insights | Parallel; optional D11 consumer |
| Phase 16 approval/remediation | Needs D10 verify |

Implementation todos and test trees: `tests/diagnostic/d01/` … when coding starts.
