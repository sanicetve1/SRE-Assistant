# Diagnostic Reasoning System — Draft v0 (for review)

> **Status:** R0–R5 **implemented** (flag `DIAGNOSTIC_REASONING`); deepen planner + crash/pull pack live  
> **Intent:** evolve D01–D07 from “opaque scorers + hop walk story” into an explicit **Fact → Finding → Hypothesis → Decision** reasoner  
> **Does not replace:** `InvestigationSnapshot`, `CauseId`, `diagnose()`, playbooks, evidence pack, LLM narration  
> **First domain worked:** `route_http_503` (traffic/route unavailability with OpenShift Route semantics)  
> **Flag:** `DIAGNOSTIC_REASONING=off|shadow|on` (default **off**; hybrid fallback when `on`)

---

## 0. One-sentence model

The engine does **not** walk a decision tree. It maintains a **blackboard of findings**, scores **competing hypotheses** with transparent contracts, and stops when a **shared decision policy** says declare / compete / deepen / inconclusive.

The Route → Service → Endpoints → Pods chain remains:

- the **baseline collector order** (cheap facts first), and
- the **explanation projector** for UI,

not the inference control plane.

---

## 1. What we already have (keep)

| Asset | Keep as |
|-------|---------|
| `InvestigationSnapshot` | Fact bag / sensor input |
| `CauseId` catalog | Hypothesis IDs (stable API) |
| `score_all` + `pick_winner` | Evolve into contract scorer + decision policy |
| `Diagnosis` | Output (extend fields; don’t break) |
| `plan_next_probe` | Evolve into information-gain deepen |
| AppFlow hops | Baseline observations + `failing_hop` for UX |
| LLM / evidence pack | Narrate declared diagnosis only |

**Gap today:** scorers are opaque floats; findings are implicit; deepen is hop-heuristic; cross-cause competition is thin (`open_hypotheses` only when scores are close).

---

## 2. Core abstractions

```text
SymptomFamily
  → BaselineCollectors (parallel / budgeted)
  → FactStore
  → FindingCompilers (pure)
  → FindingStore (+ FP guards)
  → HypothesisContracts (support / weaken / exclude)
  → Ranker (shared formula)
  → DecisionPolicy (declare | compete | need_data | inconclusive)
  → DeepenPlanner (only if need_data)
  → ExplanationProjector (hop spine story for UI)
```

### 2.1 SymptomFamily (entry)

Not “any fail.” A family selects priors + baseline bundle.

```text
SymptomFamilyId =
  | route_http_503          # traffic hop fail/5xx OR operator “route returns 503”
  | route_unreachable        # DNS/admit/missing route (may not be HTTP 503)
  | workload_not_ready       # desired>0, ready<desired, no traffic signal needed
  | pod_crash_or_pull        # CrashLoop / ImagePull / ConfigError primary
  | namespace_blast_radius   # many apps failing same pattern (shared cause)
```

**Entry for `route_http_503` (any one is enough):**

| Signal | Source reliability |
|--------|-------------------|
| hop `traffic` status `fail`/`warn` with 5xx/timeout detail | high |
| hop `route` fail + downstream endpoints fail | medium |
| hop `endpoints` fail with 0 ready **and** route exists/admitted | medium |
| dashboard overall fail with failing_hop in `{traffic,route,endpoints}` | medium |

Non-entry (defer to other families): pure `CrashLoop` with no traffic/endpoints symptom; quota Pending with healthy traffic hop.

### 2.2 Fact (raw)

Immutable observation. Prefer structured keys over free text.

```text
Fact {
  key: string           # e.g. "endpointslice.ready_count"
  value: JSON           # 0 | true | {app:foo} | ...
  resource: string      # "endpoints/foo" | "pod/bar"
  source: string        # "appflow" | "mcp.pods_list" | "detector.selector"
  observed_at: datetime
  ttl_hint_sec: int     # freshness window for scoring
}
```

**Baseline fact keys for `route_http_503`:**

| Key | Healthy |
|-----|---------|
| `route.exists` | true |
| `route.admitted` | true |
| `route.to_service` | == expected service name |
| `service.exists` | true |
| `service.selector` | non-empty map |
| `service.ports[]` | defined |
| `endpointslice.ready_count` | ≥ 1 |
| `endpointslice.not_ready_count` | recorded |
| `workload.desired` / `workload.ready` | desired≥1, ready≥1 when traffic expected |
| `pods[].phase` / `ready` / `symptoms` / `restarts` | Running+Ready, empty symptoms |
| `events[]` scoped | no recent Probe/Failed/Backoff for app |
| `resources.selector_mismatch` | false (from existing detector) |
| `resources.port_mismatch` | false |

### 2.3 Finding (interpreted)

Pure function of FactStore (+ optional guards). Findings are what hypotheses bind to.

```text
Finding {
  id: FindingId
  severity: info|medium|high|critical
  confidence: 0..1          # compiler certainty that finding is true
  reliability: 0..1         # source trust
  freshness: 0..1           # age vs ttl
  resources: [ref...]
  evidence_refs: [fact_key...]
  fp_suppressed: bool       # true → do not feed scorers
}
```

#### Finding catalog (v0 for this domain)

| FindingId | Assert when | Severity |
|-----------|-------------|----------|
| `F_ROUTE_MISSING` | `route.exists=false` | high |
| `F_ROUTE_NOT_ADMITTED` | admitted=false | high |
| `F_ROUTE_WRONG_SERVICE` | to_service ≠ app service | high |
| `F_SERVICE_MISSING` | service.exists=false | high |
| `F_ENDPOINTS_READY_ZERO` | ready_count=0 | high |
| `F_ENDPOINTS_NOT_READY_ONLY` | ready=0 ∧ not_ready>0 | high |
| `F_ENDPOINTS_READY_OK` | ready≥1 | info (suppressor) |
| `F_SELECTOR_MISMATCH` | detector or 0 pods match selector while pods exist in ns | high |
| `F_PORT_MISMATCH` | targetPort ≠ containerPort | high |
| `F_NO_PODS` | matching pods empty | high |
| `F_SCALED_TO_ZERO` | desired=0 | high |
| `F_PODS_PENDING` | any Pending / unschedulable | high |
| `F_PODS_CRASHING` | CrashLoopBackOff | high |
| `F_PODS_IMAGE_PULL` | ImagePullBackOff / ErrImagePull | high |
| `F_PODS_CONFIG_ERROR` | CreateContainerConfigError | high |
| `F_PODS_RUNNING_NOT_READY` | Running ∧ ready=false, no crash/pull | high |
| `F_PROBE_FAILURE_EVENTS` | Unhealthy / Probe failure events recent | medium |
| `F_OOM` | OOMKilled / exit 137 | high |
| `F_QUOTA_EXCEEDED` | quota events / platform.quota_exceeded | high |
| `F_ROLLOUT_IN_PROGRESS` | surge/unavailable within grace window | medium (FP) |
| `F_TRAFFIC_HTTP_5XX` | traffic hop 5xx | high |
| `F_BLAST_MANY_ROUTES` | ≥N apps same NS/cluster same fail pattern | medium |
| `F_NETWORK_POLICY_ISOLATED` | platform isolated + connectivity fail + pods ready | medium |

**FP guards (finding suppressed or downgraded):**

| Guard | Effect |
|-------|--------|
| `F_ROLLOUT_IN_PROGRESS` ∧ age < 120s ∧ not_ready>0 | suppress hard declare on readiness; allow compete |
| Headless service | do not emit `F_ENDPOINTS_READY_ZERO` as traffic root |
| ExternalName / no selector | suppress selector/endpoints pod hypotheses |
| Canary weight 0 alternate | do not treat zero-weight backend emptiness as primary |
| Ready endpoints ≥1 | suppress `no_pods` / `scaled_to_zero` as explanation of 503 |

### 2.4 Hypothesis contract (not an if/else branch)

Every `CauseId` becomes a contract:

```text
HypothesisContract {
  id: CauseId
  symptom_priors: { SymptomFamilyId → prior }   # 0..1
  requires_any: [FindingId...]                  # else score stays 0
  support: [{finding, weight}]                  # weight 0..1
  weaken:  [{finding, weight}]
  exclude: [FindingId...]                       # ⇒ RULED_OUT (-1)
  layer: HopId                                  # nearest causal layer (UX + consistency bonus)
  min_reliability: float                        # ignore support below this
}
```

Scorers become **interpreters of contracts**, not one-off logic forests.

---

## 3. Shared scoring formula (transparent)

```text
RULED_OUT = -1.0

raw(H) =
  prior(H | symptom_family)
  + Σ support_i.weight * finding.confidence * finding.reliability * finding.freshness
  − Σ weaken_j.weight * finding.confidence * finding.reliability * finding.freshness

if any exclude finding present (and not fp_suppressed):
  score(H) = RULED_OUT
else if requires_any unmet:
  score(H) = 0
else:
  score(H) = clamp(raw(H), 0, 1)
             * layer_consistency(H)      # 1.0 if H.layer matches first broken hop band; else 0.85–0.95
             * blast_multiplier(H)       # e.g. 1.1 for shared causes when F_BLAST_MANY_ROUTES
```

**Tie-break (deterministic):** higher score → higher `CAUSE_PRIORITY` specificity (existing tuple) → stable id sort.

**Auditability:** every Diagnosis must be able to dump:

```text
hypothesis_breakdown: [{
  id, score, prior, support_terms[], weaken_terms[], excluded_by?
}]
```

(field can be debug-only / shadow first.)

---

## 4. Decision policy (stop conditions)

Tunable constants (map to existing `DIAGNOSTIC_MIN_CONFIDENCE` where possible):

| Constant | Default | Meaning |
|----------|---------|---------|
| `T_DECLARE` | 0.85 | declare single root cause |
| `T_COMPETE` | 0.60 | eligible to appear as competing |
| `GAP` | 0.15 | min lead to declare alone |
| `T_WEAK` | 0.55 | below → inconclusive unless deepen available |
| `MAX_DEEPEN` | 2–3 | per investigation (align probe budget) |

```text
positives = hypotheses with score > 0, not ruled out
top, second = best two

if top.score >= T_DECLARE and (second is None or top-second >= GAP):
  status = complete
  root_cause = top.id

elif top.score >= T_COMPETE and second.score >= T_COMPETE and top-second < GAP:
  status = complete          # or new status "competing" if we extend DiagnosisStatus
  root_cause = top.id        # primary
  open_hypotheses = [second, ...]
  confidence = top.score * 0.9   # haircut for competition

elif missing_fact = best_information_gain(positives, gaps):
  status = needs_probe
  next_probe = collector_for(missing_fact)
  open_hypotheses = top-N positives

elif top.score >= T_WEAK:
  status = inconclusive
  root_cause = top.id        # best effort, low confidence

else:
  status = inconclusive
  root_cause = null
```

**Map to existing `DiagnosisStatus`:** keep `complete | needs_probe | inconclusive | skipped`. Represent competition via `open_hypotheses` + confidence haircut until a schema bump adds `competing`.

---

## 5. Reasoning loop (pseudocode)

```text
function reason(symptom: SymptomFamilyId, snapshot0: InvestigationSnapshot) -> Diagnosis:
  facts = baseline_collect(symptom, snapshot0)          # mostly already in snapshot/hops/detectors
  deepen_used = 0

  loop:
    findings = compile_findings(facts)                  # apply FP guards
    apply_suppressors(findings)                         # e.g. ready endpoints ⇒ demote empty-pod story

    active = hypotheses_for(symptom)                    # prior > 0
    scores = {}
    for H in active:
      scores[H] = score_contract(H, findings, symptom)

    decision = decide(scores, gaps(facts, findings, scores))

    if decision.status != needs_probe:
      return project_diagnosis(decision, findings, scores, facts)

    if deepen_used >= MAX_DEEPEN:
      return project_diagnosis(decision.as_inconclusive(), ...)

    probe = decision.next_probe
    new_facts = run_collector(probe)                    # MCP / targeted read
    facts = merge(facts, new_facts)
    deepen_used += 1
```

**Scheduling of baseline (not DFS diagnosis):**

```text
parallel_ok:
  route facts, service facts, endpoints facts, workload desired/ready, pod list summary

deepen_examples (only if score swing expected):
  events_list          if readiness vs crash compete
  endpointslice detail if ready vs not_ready unknown
  describe probe       if port_mismatch vs readiness compete
  platform/router hint if F_BLAST_MANY_ROUTES
```

**Information gain (simple, deterministic):**

```text
gain(fact_key) = max over H,H' of |expected Δ(score_H - score_H')| if fact goes true vs false
prefer higher gain / lower cost
cost: events < describe < node metrics
```

---

## 6. Dependency awareness as suppressors (not a linked list)

```text
if F_ROUTE_MISSING or F_ROUTE_NOT_ADMITTED:
  suppress app-runtime hypotheses unless also explaining admission
  (still record pod findings as secondary context)

if F_SERVICE_MISSING:
  rule out readiness/crash/selector as primary for 503

if F_ENDPOINTS_READY_OK and F_TRAFFIC_HTTP_5XX:
  demote empty-backend hypotheses
  boost traffic_http_error, network_policy_blocked, port_mismatch, app 5xx

if F_SCALED_TO_ZERO:
  exclude readiness_failing, selector_mismatch (no pods to mismatch)

if F_QUOTA_EXCEEDED and F_PODS_PENDING:
  prefer resource_quota_exceeded over generic pod_unschedulable

if F_BLAST_MANY_ROUTES:
  boost platform/router hypotheses; haircut single-app crash unless local evidence strong
```

This is how Route → … → Quota appears **without** encoding it as nested if/else.

---

## 7. Worked domain: `route_http_503`

### 7.1 Active hypothesis set (priors)

| CauseId | Prior | Layer |
|---------|------:|-------|
| `route_missing` | 0.15 | route |
| `route_not_admitted` | 0.20 | route |
| `selector_mismatch` | 0.25 | endpoints |
| `port_mismatch` | 0.20 | service |
| `scaled_to_zero` | 0.30 | workload |
| `no_pods` | 0.20 | pods |
| `pod_unschedulable` | 0.20 | pods |
| `resource_quota_exceeded` | 0.15 | pods |
| `image_pull` | 0.25 | container |
| `crash_loop` | 0.25 | container |
| `oom_killed` | 0.15 | container |
| `config_key_missing` | 0.20 | container |
| `readiness_failing` | 0.30 | container |
| `traffic_http_error` | 0.15 | traffic |
| `network_policy_blocked` | 0.10 | traffic |
| `rollout_stuck` | 0.10 | workload |
| `healthy` | 0.05 | — (only if no fail signals) |

### 7.2 Decision table — contracts (support / weaken / exclude)

Legend: **S** support weight, **W** weaken, **X** exclude.

#### `route_not_admitted`

| Clause | Finding | W |
|--------|---------|---|
| requires | `F_ROUTE_NOT_ADMITTED` | — |
| S | `F_ROUTE_NOT_ADMITTED` | 0.70 |
| W | `F_ENDPOINTS_READY_ZERO` (local backends may still be bad but not primary) | 0.10 |
| X | `F_ROUTE_MISSING` | — |

#### `selector_mismatch`

| Clause | Finding | W |
|--------|---------|---|
| requires_any | `F_SELECTOR_MISMATCH` \| (`F_ENDPOINTS_READY_ZERO` ∧ `F_NO_PODS` with pods elsewhere — detector preferred) | — |
| S | `F_SELECTOR_MISMATCH` | 0.65 |
| S | `F_ENDPOINTS_READY_ZERO` | 0.20 |
| W | `F_PODS_RUNNING_NOT_READY` (pods match but not ready → not selector) | 0.50 |
| X | `F_ENDPOINTS_READY_OK` | — |
| X | `F_SCALED_TO_ZERO` | — |

#### `readiness_failing`

| Clause | Finding | W |
|--------|---------|---|
| requires_any | `F_ENDPOINTS_READY_ZERO` \| `F_ENDPOINTS_NOT_READY_ONLY` \| `F_TRAFFIC_HTTP_5XX` | — |
| S | `F_PODS_RUNNING_NOT_READY` | 0.55 |
| S | `F_PROBE_FAILURE_EVENTS` | 0.30 |
| S | `F_ENDPOINTS_NOT_READY_ONLY` | 0.25 |
| W | `F_SELECTOR_MISMATCH` | 0.55 |
| W | `F_PODS_CRASHING` | 0.40 |
| W | `F_ROLLOUT_IN_PROGRESS` | 0.25 |
| X | `F_NO_PODS` | — |
| X | `F_SCALED_TO_ZERO` | — |
| X | `F_ROUTE_NOT_ADMITTED` (as primary; optional soft) | — |

#### `crash_loop`

| Clause | Finding | W |
|--------|---------|---|
| requires | `F_PODS_CRASHING` | — |
| S | `F_PODS_CRASHING` | 0.70 |
| S | `F_ENDPOINTS_READY_ZERO` | 0.15 |
| W | `F_OOM` | 0.35 (prefer oom_killed) |
| X | `F_ENDPOINTS_READY_OK` ∧ no crashing pods left | — |

#### `scaled_to_zero`

| Clause | Finding | W |
|--------|---------|---|
| requires | `F_SCALED_TO_ZERO` | — |
| S | `F_SCALED_TO_ZERO` | 0.75 |
| S | `F_NO_PODS` | 0.15 |
| X | desired>0 facts / not `F_SCALED_TO_ZERO` | — |

#### `traffic_http_error` (backends exist)

| Clause | Finding | W |
|--------|---------|---|
| requires | `F_TRAFFIC_HTTP_5XX` | — |
| S | `F_ENDPOINTS_READY_OK` | 0.45 |
| S | `F_TRAFFIC_HTTP_5XX` | 0.40 |
| W | `F_ENDPOINTS_READY_ZERO` | 0.60 |
| W | `F_PORT_MISMATCH` | 0.30 |
| X | none hard | — |

#### `port_mismatch`

| Clause | Finding | W |
|--------|---------|---|
| requires | `F_PORT_MISMATCH` | — |
| S | `F_PORT_MISMATCH` | 0.65 |
| S | `F_TRAFFIC_HTTP_5XX` or `F_ENDPOINTS_READY_OK` | 0.20 |
| W | `F_PODS_CRASHING` | 0.25 |
| X | `F_SERVICE_MISSING` | — |

*(Remaining causes follow the same table pattern; omit here for review focus.)*

### 7.3 Explanation projector (UI tree — after decide)

Only for narration / hop insight — **not** used to choose the cause:

```text
declared readiness_failing:
  Route: exists, admitted ✓
  Service: exists ✓
  Endpoints: ready=0, notReady=3  ← failing_hop
  Pods: Running, Ready=False
  Why: probe failures / not ready
  Ruled out: selector_mismatch (pods match), scaled_to_zero (desired>0)
```

---

## 8. Output schema (compatible extension)

Keep current `Diagnosis`; add optional fields behind schema_version bump when implementing:

```text
Diagnosis {
  # existing
  root_cause, confidence, status, failing_hop,
  evidence, ruled_out, open_hypotheses, next_probe, operator_actions, summary

  # proposed additions
  symptom_family: SymptomFamilyId
  supporting_evidence: [EvidenceFact]      # split from generic evidence
  contradicting_evidence: [EvidenceFact]
  affected_resources: [string]
  remediation: [OperatorAction]            # alias of operator_actions
  validation_steps: [string]               # deterministic checks post-fix
  unresolved_questions: [string]           # from gaps()
  findings: [FindingId]                    # shadow/debug
  hypothesis_scores: [{id, score}]         # shadow/debug
}
```

LLM may paraphrase `summary` / validation wording; must not change `root_cause` when `status=complete` and confidence ≥ T_DECLARE.

---

## 9. Test matrix (domain `route_http_503`)

### Positive (must declare)

| Case | Key findings | Expected |
|------|--------------|----------|
| P1 Route not admitted | `F_ROUTE_NOT_ADMITTED` | `route_not_admitted` ≥0.85 |
| P2 Selector mismatch | mismatch + ready=0 + pods exist unmatched | `selector_mismatch` |
| P3 Scaled to zero | desired=0 + no pods | `scaled_to_zero` |
| P4 CrashLoop | crashing + ready=0 | `crash_loop` |
| P5 Readiness | Running not Ready + not_ready endpoints + probe events | `readiness_failing` |
| P6 Image pull | ImagePullBackOff + ready=0 | `image_pull` |
| P7 Port mismatch | ports disagree + ready endpoints + 503 | `port_mismatch` or compete with traffic |

### Negative (must not declare wrong)

| Case | Trap | Must not win |
|------|------|--------------|
| N1 Ready backends + 503 | empty-pod story | `no_pods`, `scaled_to_zero` |
| N2 Desired=0 | readiness | `readiness_failing` |
| N3 Admitted=false | crash as primary | `crash_loop` primary |
| N4 Healthy hops | any fail cause | `healthy` or inconclusive only |

### Edge / FP

| Case | Behavior |
|------|----------|
| E1 Rollout surge <120s, not_ready>0 | compete or needs_probe; no hard readiness declare |
| E2 Headless service | no endpoints-empty → readiness declare |
| E3 AlternateBackend weight 0 | ignore empty canary |
| E4 Quota + Pending | `resource_quota_exceeded` over bare unschedulable |

### Ambiguous

| Case | Behavior |
|------|----------|
| A1 Not ready pods, no probe events, no mismatch flag | `needs_probe` → events_list; then re-score |
| A2 readiness ≈ crash scores within GAP | `open_hypotheses` both; haircut confidence |
| A3 Many routes 503, local pods Ready | boost NP/router; compete `traffic_http_error` vs `network_policy_blocked` |

Golden fixtures should assert: `root_cause`, `status`, `ruled_out` contains X, and optionally top-2 scores.

---

## 10. Mapping to current code (migration, not rewrite)

| Today | Target |
|-------|--------|
| `_score_*` functions return magic floats | Thin wrappers calling `score_contract(H, findings)` |
| Implicit symptom parsing in scorers | `compile_findings(snapshot)` first |
| `first_active_hop` drives mental model | Keep for `failing_hop` UX; **do not** limit which hypotheses score |
| `plan_next_probe` hop heuristics | Gap/information-gain against active top hypotheses |
| `ARCHITECTURE.md` §4.1 “score causes for that hop only” | **Amend:** score all symptom-active hypotheses; hop is explanation/layer bonus only |
| D08 probe adapters | Feed FactStore for deepen |

Suggested implementation slices (after review):

| ID | Slice |
|----|-------|
| **R0** | FindingId enum + compilers from existing snapshot/detectors (shadow log findings) |
| **R1** | Convert 5 causes used by 503 to contracts; dual-run vs old scorers |
| **R2** | Decision policy + breakdown dump; parity tests on fixtures |
| **R3** | Information-gain planner replaces hop-only `plan_next_probe` for this family |
| **R4** | Explanation projector for UI / evidence pack |
| **R5** | Next symptom family (`pod_crash_or_pull`) reusing same loop |

---

## 11. Explicit non-goals (this draft)

- LLM choosing or vetoing `root_cause` at runtime  
- Full Bayesian network / probabilistic programming  
- Replacing AppFlow hop collection  
- Encoding the entire OpenShift platform in one mega-tree  
- Auto-mutate without existing approval gates  

---

## 12. Review questions (for next pass)

1. **Symptom families:** is `route_http_503` the right first cut, or should entry be hop-derived only (`failing_hop in {traffic,endpoints,route}`)?
2. **Competition status:** keep encoding via `open_hypotheses`, or add `DiagnosisStatus="competing"`?
3. **Contract authoring:** YAML/JSON catalogs vs Python dataclasses (testability vs reviewability)?
4. **Suppressor engine:** separate rule list vs baking suppressions into weaken/exclude only?
5. **Parity bar for R1:** 100% match on current Tier-1 fixtures, or allow intentional wins where contracts are stricter (e.g. readiness FP during rollout)?

---

## Appendix A — Minimal types (sketch)

```python
# sketch only — not committed API

FindingId = Literal["F_ROUTE_NOT_ADMITTED", "F_ENDPOINTS_READY_ZERO", ...]

@dataclass(frozen=True)
class Finding:
    id: FindingId
    severity: str
    confidence: float
    reliability: float
    freshness: float
    resources: tuple[str, ...]
    fp_suppressed: bool = False

@dataclass(frozen=True)
class EvidenceClause:
    finding: FindingId
    weight: float

@dataclass(frozen=True)
class HypothesisContract:
    id: CauseId
    layer: HopId
    priors: dict[str, float]
    requires_any: tuple[FindingId, ...]
    support: tuple[EvidenceClause, ...]
    weaken: tuple[EvidenceClause, ...]
    exclude: tuple[FindingId, ...]
```

## Appendix B — One scoring example

**Inputs:** ready=0, not_ready=3, pods Running not Ready, ProbeFailure events, selector match OK, desired=2, route admitted.

| Hypothesis | Prior | Support | Weaken | Score (approx) |
|------------|------:|---------|--------|----------------|
| readiness_failing | 0.30 | 0.55+0.30+0.25 | 0 | ~0.92 → declare |
| selector_mismatch | 0.25 | 0 (no mismatch finding) | — | 0 (requires unmet) |
| crash_loop | 0.25 | 0 | — | 0 |
| traffic_http_error | 0.15 | weak (no ready backends) | 0.60 empty | low / ruled soft |

**Decision:** `complete`, `root_cause=readiness_failing`, `failing_hop=endpoints`.
