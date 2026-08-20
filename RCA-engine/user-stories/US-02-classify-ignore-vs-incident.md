# US-02 — Classify expected vs kube-driven replace/restart

**Status:** v1  
**Source:** RCA-engine requirements — classify ignore vs incident

## Story

As an SRE,  
I want rollouts, scale, and manual deletes treated as expected,  
so that RCA and (later) mail only fire when Kubernetes restarted or replaced the pod because of a **failure**.

## In scope

| Ignore / low priority | Incident (RCA-worthy) |
|---|---|
| Deployment / GitOps rollout (new ReplicaSet / spec change) | OOM, crash, liveness kill |
| Manual `oc delete pod` / user restart when identifiable | Eviction (node pressure) |
| Scale / HPA | Restart spike with no matching deploy |
| `oc rollout restart` | UID replace with kube failure evidence |

Unclear cases: store as `unknown` with timestamp `T`.

## Out of scope

- Inferring “slow DB query” from API data.
- Mail filters (reuse this classification in US-07).

## Acceptance criteria

1. A normal image rollout does not look like an OOM incident.
2. An OOM or crash replace is marked RCA-worthy.
3. Classification uses API/ReplicaSet/event evidence only, not logs.
