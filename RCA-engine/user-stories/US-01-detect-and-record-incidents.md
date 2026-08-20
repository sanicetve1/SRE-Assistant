# US-01 — Detect and record kube-driven pod incidents (API only)

**Status:** v1  
**Source:** RCA-engine requirements — cluster trigger + incident record

## Story

As an SRE,  
I want the platform to notice when a watched app’s pod is restarted, replaced, or evicted **from the Kubernetes API**,  
so that the event is still recorded after kube self-heals and the dashboard looks healthy.

## Why

OpenShift often kills/recreates pods. A refresh-only status board then shows green. `oc logs` on the new pod does not hold the failure. The API server does not decide replacements; kubelet writes status/events and the ReplicaSet creates a new pod. We must snapshot that at detection time.

## In scope

- Poll or Watch **pods + events** in `WATCH_NAMESPACES` on a modest interval (~20s–60s).
- Detect: `restartCount` up, `OOMKilled` / exit 137, crash, probe Unhealthy/Killing, eviction, pod UID/name replaced for the same workload.
- Persist an incident: app, namespace, workload, old/new pod if known, time `T`, kube reason (or `unknown`).
- Dedupe flaps (same app + reason within a cooldown).
- **Do not** query ELK or HTTP-probe apps on this loop.

## Out of scope

- Application root cause (slow DB, leak) — that is ELK/RCA (US-03).
- Per-app knowledge base of recurring issues (US-06).
- Email (US-07).

## Acceptance criteria

1. Given a watched Deployment whose pod is `OOMKilled` or replaced, an incident exists even after the new pod is Ready.
2. If the API has no reason, the incident reason is `unknown` — not invented.
3. The watch loop does not tail application logs and does not call ELK.
4. Repeat events in the cooldown window do not create a storm of duplicate incidents.

## Notes

Recording incidents ≠ building a knowledge base. US-01 is a **timeline of events**. US-06 is **learned known issues per app**.
