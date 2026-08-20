# SRE Assistant — High-Leverage Next Plan

**Status:** SA0–SA1 implemented (code + validation kit); SNO deploy pending API reachability  
**Goal:** Strengthen *detect → explain with proof → prescribe → verify* without becoming an OpenShift Console clone  
**Cluster target:** Full SNO (GCP) for validation; keep feature flags so thin/sandbox envs still work  
**Depends on:** Hop engine + cause catalog, remediation playbooks (RP0–RP5), live cluster reads (RP3), runtime lite (optional)

---

## Product north star

```text
Failing app
  → engine root_cause + evidence
  → “what changed?” + metrics/logs proof
  → playbook / agent steps (reads filled)
  → Approve mutate (optional execute)
  → re-scan → mark recovered or still failing
```

**Console** = browse & edit objects.  
**This product** = conclude what’s wrong, prove it, guide the fix, confirm recovery.

---

## Design rules (non-negotiable)

1. **Engine remains truth** — LLM may narrate/adapt steps; it does not invent `root_cause` when the engine has one.
2. **New data must change a decision** — cause, confidence, playbook step, or banner — or it stays out of the hero UI.
3. **Cluster signals are banners/evidence**, not always-on cluster consoles (IngressOperator, ClusterOperators).
4. **Flags first** — every slice behind a clear env flag; default off until SNO-validated.
5. **One validation namespace** — prove each slice with `sre-validate` (or equivalent) before calling it done.

---

## Explicit non-goals (this track)

- Full RBAC / SCC audit UI
- ClusterOperator / upgrade management console
- StorageClass marketplace / PV browser
- Always-on IngressController detail page
- Replacing Grafana (metrics are *inputs*, not a chart product)
- Auto-mutating the cluster without Approve (unless existing execute flag is on)

---

## Phase map (build in order)

| ID | Name | Outcome |
|----|------|---------|
| **SA0** | Enrichment on + validation NS | Foundation: metrics/quota/NP visible on SNO |
| **SA1** | Change + image digest on fails | “What changed?” on failing cards |
| **SA2** | Metrics into scorers | mem%/restart-rate influence causes |
| **SA3** | Logs into evidence pack | Analyze-time log proof (scan + agent) |
| **SA4** | Multi-app / NS pressure stories | Shared-cause banners that drive triage |
| **SA5** | Ingress operator cluster signal | Mass route/traffic fail → platform hint |
| **SA6** | Close the loop | Post-Approve re-scan + recovered state |
| **SA7** | RP4 LLM narration | LLM summarizes inside rails + live results |

**Suggested calendar:** SA0–SA1 (week 1), SA2–SA3 (week 2), SA4–SA5 (week 3), SA6–SA7 (week 4). Adjust to capacity; do not skip SA0.

```mermaid
flowchart LR
  SA0[SA0 Validation NS] --> SA1[SA1 What changed]
  SA0 --> SA2[SA2 Metrics scorers]
  SA1 --> SA3[SA3 Logs in pack]
  SA2 --> SA3
  SA3 --> SA4[SA4 NS pressure]
  SA4 --> SA5[SA5 Ingress signal]
  SA3 --> SA6[SA6 Close loop]
  SA6 --> SA7[SA7 LLM RP4]
```

---

## SA0 — Enrichment on + validation NS (foundation)

**Why first:** Without this, later “metrics into scorers” and SNO demos look empty for the wrong reason.

### Scope

- Ensure in-cluster (and local) agent has:
  - `APP_CARD_ENRICHMENT=true`
  - `WATCH_NAMESPACES` includes validation project
  - SA RBAC for pods/logs/events/routes **and** `metrics.k8s.io` (+ nodes if headroom required)
- Add `scripts/sno-enrichment-validation/` (or document reuse of `sandbox-app-flows` + `flow-platform`):
  - Project e.g. `sre-validate`
  - ResourceQuota + LimitRange
  - NetworkPolicy sample
  - `flow-healthy`-style app with CPU/mem requests/limits + light burn
  - Optional PVC / HPA / PDB from existing platform manifests
- Checklist README: what must appear on app card vs NS platform panel

### Pass criteria

- [ ] Live CPU/mem bars (or usage strings) on the healthy validation app  
- [ ] NS panel shows quota and/or limitrange (not only “none”)  
- [ ] NP / traffic posture or NP count visible when NP applied  
- [ ] Documented RBAC manifest for `ocp-agent` SA on SNO  

### Out of scope

- New causes, LLM, ingress operator

---

## SA1 — Change + image digest on fails (“what changed?”)

**Status:** implemented (digest + RS previous image + scan-over-scan delta + UI block)  
**Flags:** `DASHBOARD_CHANGE_DIGEST=true`, `DASHBOARD_WHAT_CHANGED=true`

**Why:** SREs ask this before deep diving YAML.

### Scope

- Extend change/rollout context (or enrichment) with:
  - Container image reference
  - Image **digest** when resolvable (status or ImageStream)
  - Rollout generation / `observedGeneration` if cheap
  - Relative time: last rollout / restart (already partial)
- UI: on **fail/warn** cards only (or collapsed on healthy):
  - `Changed: image …@sha256:… · rollout 12m ago`
- Feed digest + change age into evidence pack for agent analysis

### Flag

`DASHBOARD_CHANGE_DIGEST=true` (or fold into enrichment if always-on once stable)

### Pass criteria

- [ ] Failing sandbox/SNO app shows image + digest (or clear “digest unavailable”)  
- [ ] Evidence pack includes `change.image` / `change.digest` / `change.last_rollout_at`  
- [ ] Healthy apps do not get a noisy “change” hero block  

### Out of scope

- Full ImageStream/Build history browser (that’s SA3-adjacent / later provenance)

---

## SA2 — Metrics into scorers

**Why:** Turns capacity from “display” into “diagnosis.”

### Scope

- When enrichment metrics exist, scorers may boost/adjust:
  - `oom_killed` / crash path if mem usage ≈ limit or OOM terminations
  - `pod_unschedulable` / pressure if NS quota hot + Pending
  - Optional: restart rate over window if events/pod status support it
- Keep rules **deterministic** and unit-tested with fixtures
- If metrics `no_metrics` / rbac_denied → scorers behave as today (no penalty)

### Flag

`DIAGNOSTIC_METRICS_SCORING=true`

### Pass criteria

- [ ] Fixture: high mem% + OOM termination → prefers `oom_killed` over generic crash when both possible  
- [ ] Fixture: metrics unavailable → same scores as pre-SA2  
- [ ] SNO validation app under mem pressure (or crashloop OOM scenario) shows improved cause text/confidence  

### Out of scope

- Grafana panels; PromQL ad hoc from LLM

---

## SA3 — Logs into evidence pack (analyze + optional scan)

**Why:** Playbooks already run live logs; pack should carry snippets for scoring UI and RP4.

### Scope

- At **agent analysis** time (required): attach truncated log snippets to evidence pack (you have pieces of this)
- Optional at **scan** time for fail/warn only (`ENABLE_SMART_ENRICHMENT` already skips healthy):
  - Tail N lines / previous container for CrashLoop
  - Cap size; never block scan > budget ms
- Surface 1–3 lines under diagnosis or startup triage (not a log viewer)

### Flag

`DASHBOARD_LOG_EVIDENCE=true` (scan-time); agent path can follow live-read flag

### Pass criteria

- [ ] Crashloop analyze job: evidence pack contains log snippet; playbook log step `result` filled  
- [ ] Scan of healthy app does not fetch logs  
- [ ] Hard truncation + timeout tests  

### Out of scope

- Full log search / Loki UI (wire Loki later as alternate source, same pack shape)

---

## SA4 — Multi-app / NS pressure stories

**Why:** Platform issues look like many “app” fails; SREs need the shared story.

### Scope

- Strengthen namespace banners (E4 exists):
  - Quota exceeded / headroom critical
  - NP isolation correlating with traffic fails
  - Same `root_cause` on ≥N apps (e.g. image_pull_secret_missing)
- Banner CTA: “Run platform triage” / filter apps affected
- Diagnosis summary line: `Shared with 3 apps in demo-app-san`

### Flag

`DASHBOARD_NS_PRESSURE_STORIES=true` (or evolve existing banner flag)

### Pass criteria

- [ ] Validation NS with hot quota + 2 Pending apps → one banner naming quota + affected apps  
- [ ] Single-app fail with no NS pressure → no noisy banner  
- [ ] Banner links/filter works in UI  

### Out of scope

- Cluster-wide ACM-style multi-cluster

---

## SA5 — Ingress operator as cluster signal (conditional)

**Why:** Mass route/traffic failure is often router/platform, not each app.

### Scope

- Read (cluster-scoped, cached ~1–5 min):
  - `ClusterOperator` `ingress` conditions
  - Optional: router pod Ready in `openshift-ingress`
  - Optional: default `IngressController` Available
- **Emit only when:**
  - ≥2 apps in watch set have `route`/`traffic` fail/warn **or** many `route_not_admitted`
  - **and** ingress operator Degraded / router not Ready
- UI: cluster/NS banner + evidence on those apps — not a permanent Ingress panel

### Flag

`DASHBOARD_INGRESS_SIGNAL=true`

### RBAC

Document ClusterRole fragment: get/list ClusterOperator, list pods in `openshift-ingress`, get IngressController

### Pass criteria

- [ ] Unit: degraded operator + 3 traffic fails → banner  
- [ ] Unit: healthy operator + 1 traffic fail → no ingress banner  
- [ ] SNO: can read operator with agent SA (or skip gracefully with `rbac_denied`)  

### Out of scope

- IngressController tuning UI; cert management; LB provider details

---

## SA6 — Close the loop (Approve → re-scan → recovered)

**Why:** Assistant isn’t done at “here’s the command.”

### Scope

- After Approve (and optional execute) on mutate:
  1. Enqueue targeted refresh for that app/NS (runtime lite refresh API if present)
  2. Re-run lightweight diagnosis
  3. Update agentic/job UI:
     - `recovered` if overall ok / cause healthy  
     - `still_failing` with new cause/evidence if not  
- Show on card: `Mutate approved → re-scan → Recovered` or `Still failing: …`

### Flag

`DASHBOARD_AGENTIC_VERIFY_AFTER_APPROVE=true`

### Pass criteria

- [ ] Scale-from-zero path: Approve scale → re-scan → app not fail (sandbox/SNO)  
- [ ] Reject mutate → no verify loop  
- [ ] Execute off (handoff only): still offer “I ran it — re-check” button that triggers verify  

### Out of scope

- Arbitrary multi-step auto-remediation beyond allowlisted mutate

---

## SA7 — RP4 LLM narration (rails-bound)

**Why:** Turn live results + engine cause into a crisp SRE paragraph and tightened plan.

### Scope (align with REMEDIATION-PLAYBOOKS-PLAN RP4)

- Input: evidence pack + playbook skeleton + live step results (+ change/metrics/logs from SA1–SA3)
- Output: updated `remediation_plan` summary + optional reorder/skip of **read/verify** only
- Must keep engine `root_cause` unless inconclusive
- Mutate commands remain allowlist-only
- Fallback: deterministic playbook if LLM down

### Flag

`DASHBOARD_AGENTIC_LLM_ADAPT=true` (requires LLM configured)

### Pass criteria

- [ ] Crashloop with log “intentional failure”: summary mentions that line; root_cause still `crash_loop`  
- [ ] LLM unavailable: plan unchanged from RP1/RP5  
- [ ] LLM cannot introduce `oc delete` not already in allowlisted mutate step  

### Out of scope

- Free-form tool invention; LLM choosing writes

---

## Validation kit (shared across phases)

Maintain one SNO project (suggested name: `sre-validate`):

| Workload | Proves |
|----------|--------|
| Healthy app w/ burn + requests/limits | SA0 metrics |
| Quota near-limit + second tiny deploy | SA0/SA2/SA4 |
| NetworkPolicy sample | SA0/SA4 |
| Crashloop / OOM scenario | SA1–SA3, SA7 |
| Scaled-to-zero | SA6 close loop |
| Selector-mismatch | hops (regression) |
| Optional: break router only in controlled test | SA5 (careful on shared SNO) |

Scripted deploy + checklist under `scripts/sno-enrichment-validation/` (SA0 deliverable).

---

## Flags summary

| Flag | Phase |
|------|--------|
| `APP_CARD_ENRICHMENT` | SA0 (enable on SNO) |
| `DASHBOARD_CHANGE_DIGEST` | SA1 |
| `DIAGNOSTIC_METRICS_SCORING` | SA2 |
| `DASHBOARD_LOG_EVIDENCE` | SA3 |
| `DASHBOARD_NS_PRESSURE_STORIES` | SA4 |
| `DASHBOARD_INGRESS_SIGNAL` | SA5 |
| `DASHBOARD_AGENTIC_VERIFY_AFTER_APPROVE` | SA6 |
| `DASHBOARD_AGENTIC_LLM_ADAPT` | SA7 |

---

## Definition of done (whole track)

An SRE on the SNO can:

1. Open a failing app and see **cause + what changed + proof** (metrics/logs/events).  
2. Run agent analysis and get a **filled playbook**, not empty steps.  
3. See a **NS/platform banner** when the issue is shared.  
4. Approve a mutate and get a **recovered / still failing** result.  
5. With LLM on, get a **clear narrative** that never overrides the engine cause.

Without ever needing a second Console for those five jobs.

---

## Suggested first implementation slice

**Ship SA0 + SA1 together** on SNO:

- Validation NS + enrichment/RBAC  
- Digest/change line on fail cards  

That makes the “full cluster vs sandbox” difference obvious before investing in scorers/LLM.
