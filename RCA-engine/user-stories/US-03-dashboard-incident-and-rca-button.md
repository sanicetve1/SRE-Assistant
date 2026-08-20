# US-03 — Show incident on dashboard and open RCA from ELK

**Status:** v1  
**Source:** RCA-engine requirements — dashboard UX + on-demand ELK

## Story

As an SRE,  
I want the existing dashboard to show that this app’s pod restarted, was recreated, or was evicted (with whatever reason the API still has), and an **RCA** button,  
so that I can pull the ELK window for that time and see matched log issues **without** an LLM.

## In scope

- Keep live hop diagnosis as it is; RCA is an add-on.
- Show incident on the app: kube reason, time, old→new pod if known.
- **RCA** button: window around `T` (e.g. T−5m … T+1m), bounded investigate loop, pattern match (US-05), structured panel + **cited log evidence** + Kibana link.
- If ELK is empty, down, or denied: say so; keep kube facts.

## Out of scope

- LLM summary.
- Polling ELK on the watch loop.
- Email (US-07).
- Standalone form (US-04).

## Acceptance criteria

1. After a kube-driven replace, the app can look hop-healthy and still show the incident.
2. Clicking RCA runs the investigate loop (capped) and shows catalog matches, **the log lines used as evidence**, and a Kibana URL.
3. No LLM is required to render the report.
4. If ELK has no hits, the evidence panel is empty/honest; kube facts remain.
