# OCP-Agent Skill Architecture

## Decision summary

OCP-Agent should use two deliberately separate skill planes:

1. **Development skills** help Codex build, test, and review this repository. They never ship in the OCP-Agent image and never participate in a customer investigation.
2. **Runtime diagnostic skills** are reviewed, versioned product content. They describe evidence requirements, read-only collection plans, deterministic hypothesis rules, and remediation playbooks. They may be inspired by marketplace skills, but they must be adapted to OCP-Agent contracts before execution.

This preserves the project's existing rule: the deterministic engine is the source of truth; an LLM may investigate and narrate within policy, but cannot invent or override a supported root cause.

## Architecture

```mermaid
flowchart TB
    subgraph BuildPlane[Development skill plane - not shipped]
        DevSkills[Codex skills]
        Review[Security and architecture review]
        UITest[Browser UI verification]
        DevSkills --> Review
        DevSkills --> UITest
    end

    subgraph SupplyChain[Runtime skill supply chain]
        Source[Official or audited skill source]
        Intake[Quarantine and review]
        Adapter[OCP skill adapter]
        Tests[Fixtures, policy, and regression tests]
        Registry[Signed/versioned skill registry]
        Source --> Intake --> Adapter --> Tests --> Registry
    end

    subgraph Runtime[OCP-Agent runtime]
        Trigger[Symptom and scope router]
        Planner[Bounded evidence planner]
        Policy[Read/mutate policy gate]
        Collect[OCP API and MCP collectors]
        Facts[Normalized facts and evidence pack]
        Engine[Deterministic diagnosis engine]
        Playbook[Remediation playbook]
        Narrator[Optional LLM narration]
        Verify[Approval and recovery verification]

        Registry --> Trigger
        Trigger --> Planner --> Policy --> Collect --> Facts --> Engine --> Playbook
        Engine --> Narrator
        Playbook --> Narrator
        Playbook --> Verify
    end

    BuildPlane -.->|builds and audits| SupplyChain
    BuildPlane -.->|tests| Runtime
```

## Plane 1: development skills

The following official curated skills are appropriate now:

| Skill | Role in this repository | Activation point |
|---|---|---|
| `security-best-practices` | Review FastAPI, configuration, secret handling, MCP boundaries, command construction, and approval flows | Security-sensitive implementation or review |
| `security-threat-model` | Model the UI/API, LLM, MCP sidecar, OCP API, credentials, Redis/cache, and approval trust boundaries | Before production exposure or enabling mutation |
| `playwright` | Verify dashboard cards, SSE progress, diagnosis drawers, approval states, and recovered/still-failing UX | UI changes and release validation |

Optional later:

| Skill | Add when | Reason not installed now |
|---|---|---|
| `gh-fix-ci` | GitHub Actions becomes the normal CI path | Existing local pytest workflow is currently sufficient |
| `gh-address-comments` | Pull-request review becomes a regular workflow | Workflow skill, not runtime SRE capability |
| `security-ownership-map` | Multiple maintainers own security-critical areas | Low value for a small/single-owner repository |
| `sentry` | The deployed application uses Sentry | No demonstrated Sentry integration |

Development skills must remain outside the application dependency graph and deployment artifact.

## Plane 2: runtime diagnostic skills

### Runtime skill contract

A runtime skill is declarative content with a small adapter, not an unrestricted prompt or shell script. Each skill should declare:

```yaml
id: ocp.workload.crashloop
version: 1.0.0
symptoms: [crash_loop, oom_killed, container_error]
scopes: [pod, workload, namespace]
required_facts: [pod_status, container_statuses, events]
optional_facts: [previous_logs, usage, limits, change_context]
read_capabilities: [pods_get, pods_log, events_list, metrics_get]
mutate_capabilities: []
budgets:
  max_calls: 8
  max_seconds: 30
  max_log_bytes: 16384
fallback: deterministic_only
```

The executable behavior must be represented by existing project contracts:

- collection through `app/connection`, `app/tools`, or approved MCP reads;
- normalization through scanner facts and `app/agentic_diag/evidence_pack.py`;
- conclusions through `app/diagnostic/reasoning` and the cause catalog;
- actions through `app/agentic_diag/playbooks.py` and `app/agentic_diag/policy.py`;
- narration through `app/agentic_diag/llm_reasoner.py`, after the engine verdict;
- recovery through the approval and re-scan path.

### Initial runtime skill packs

Build these from the project's current cause catalog and validation fixtures before importing external content:

| Pack | Skills | Existing foundations |
|---|---|---|
| Workload startup | CrashLoop/OOM, image pull, unschedulable, volume mount, readiness | Diagnostic fixtures, startup triage, pod enrichment |
| Service path | Selector mismatch, target-port mismatch, endpoint absence, route admission/TLS | Hop evidence, route probe, ingress correlation |
| Capacity | Quota, LimitRange, namespace headroom, node pressure | Platform-capacity phases and enrichment |
| Change correlation | Rollout/image change, restart change, traffic posture | Change context/memory and digest work |
| Platform shared cause | Ingress degradation, namespace-wide pressure, shared pull-secret failures | Namespace root cause and ingress platform scanner |
| Remediation/verification | Read steps, allowlisted mutation proposals, post-approval re-scan | Agentic diagnosis policy, playbooks, execute, runtime service |

Each pack should contain several narrow skills. Avoid a single generic "Kubernetes expert" skill because it is difficult to route, test, budget, and authorize safely.

## Marketplace intake policy

External skills are untrusted dependencies, including their Markdown instructions, scripts, examples, and linked resources.

Before adoption:

1. Prefer an official vendor repository with a clear license and pinned commit.
2. Read the complete skill and all invoked scripts/resources.
3. Reject skills that require unrestricted shell, arbitrary network access, broad cluster credentials, hidden telemetry, or direct mutation.
4. Record required backends and schemas. A skill is incompatible when its evidence source is absent.
5. Translate useful investigation logic into the runtime skill contract; do not execute marketplace scripts in production.
6. Add positive, negative, ambiguous, timeout, RBAC-denied, and prompt-injection tests.
7. Run in shadow mode on `sre-validate`, compare against the deterministic engine, then promote behind a feature flag.
8. Pin version and provenance; updates repeat review and regression testing.

## Candidate assessment

### Elastic official agent skills

| Candidate | Decision | Rationale |
|---|---|---|
| `observability-k8s-investigation` | Defer | Strong domain overlap, but it explicitly expects Elastic OTel/EDOT telemetry. Current evidence comes from OCP API/MCP and Kubernetes metrics/logs. Re-evaluate if EDOT is added. |
| `observability-logs-search` | Defer | Valuable when Elasticsearch/ESQL becomes a configured log provider. It should then implement a bounded log-search adapter feeding the evidence pack. |
| `observability-service-health` | Defer | Requires Elastic APM/SLO/alert data not currently present. |
| `kibana-anomaly-detection` | Defer | Useful only after Kibana ML is an intentional product dependency. |
| `elasticsearch-security-troubleshooting` | Exclude from core | Diagnoses Elasticsearch itself rather than general OCP workloads; make it an optional domain pack only for customers running Elastic. |

Do not install the full Elastic collection. Its own guidance recommends a focused set, and most skills would add irrelevant routing context.

### Generic community Kubernetes skills

Do not place a generic community Kubernetes skill in the production path. It can be used as research material only after provenance, license, instructions, scripts, and command safety are audited. The existing OCP-specific facts and deterministic engine are a better base.

## Runtime routing and precedence

Use deterministic routing before semantic/LLM routing:

1. derive symptom family and scope from scanner facts;
2. select skills whose declared symptoms/scopes match;
3. reject skills requiring unavailable capabilities or backends;
4. rank by evidence coverage and estimated information gain;
5. enforce call/time/data budgets in policy;
6. collect and normalize evidence;
7. let the engine score hypotheses and choose the verdict;
8. let the LLM explain the verdict and fill allowed read/verify steps;
9. require approval for every mutation and re-scan afterward.

Precedence is fixed:

```text
policy and RBAC
  > normalized evidence
  > deterministic engine verdict
  > reviewed playbook
  > LLM narration
  > imported marketplace wording
```

## Suggested repository layout

```text
runtime-skills/
  registry.yaml
  schemas/
    skill.schema.json
  packs/
    workload-startup/
    service-path/
    capacity/
    change-correlation/
    platform-shared-cause/
    remediation-verification/
  provenance/
    <skill-id>.yaml
tests/
  runtime_skills/
    fixtures/
    test_registry.py
    test_routing.py
    test_policy.py
    test_regressions.py
```

Keep this separate from `.agents/skills` or the user's Codex skill directory. The latter controls the development agent; `runtime-skills/` is application-owned and release-controlled.

## Phased implementation

### K0 - Contract and registry

- Define the runtime skill schema and loader.
- Validate unique IDs, semantic versions, required capabilities, and budgets.
- Add a kill switch: `RUNTIME_SKILLS_ENABLED=false`.
- No behavior change; registry can run in audit-only mode.

### K1 - Extract existing knowledge

- Represent 3-5 mature diagnoses as skills: CrashLoop/OOM, image pull, selector mismatch, route admission, and quota pressure.
- Adapters call existing collectors and scorers; do not duplicate logic.
- Prove byte-compatible verdicts when runtime skills are disabled.

### K2 - Skill router and observability

- Add deterministic routing and capability checks.
- Record selected skill/version, calls, duration, evidence sufficiency, verdict delta, and fallback reason.
- Never log secrets or unbounded log bodies.

### K3 - Shadow validation

- Run skills without changing user-visible verdicts.
- Validate against current fixtures and the `sre-validate` namespace.
- Promote only when false-positive and timeout budgets are accepted.

### K4 - Optional provider packs

- Add a provider interface for logs, metrics, traces, and changes.
- Only then adapt selected Elastic skills if Elastic/EDOT is configured.
- Provider absence must produce `unavailable`, not a weaker or invented conclusion.

### K5 - Controlled remediation

- Bind playbook mutation steps to typed, allowlisted operations.
- Preserve the human approval gate and audit record.
- Require post-action verification and a recovered/still-failing result.

## Definition of done

A runtime skill is production-ready only when:

- provenance, license, version, owner, and review date are recorded;
- every required capability is mapped to an allowlisted tool;
- unavailable evidence fails safely;
- deterministic fixtures cover positive, negative, ambiguous, and degraded cases;
- tool, time, retry, and output-size budgets are enforced;
- prompt/tool output is treated as untrusted data;
- the engine verdict cannot be silently replaced by the LLM;
- mutation requires explicit approval and is audited;
- rollback is one feature flag or registry-version change;
- the deployed image contains only reviewed runtime skills.

