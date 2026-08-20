# US-04 — Standalone RCA by index and time

**Status:** v1  
**Source:** RCA-engine requirements — standalone UI

## Story

As an SRE,  
I want a separate screen where I enter an ELK **index** (or pattern) and a **from/to** time, optionally namespace/app/pod,  
so that I can run the same RCA engine when I already know the window (ticket, Kibana) and do not have a live dashboard incident.

## In scope

- Same React app, e.g. `/rca`.
- Same engine as the dashboard RCA button.
- Kube facts optional / n/a.

## Out of scope

- A second Python microservice.
- LLM.

## Acceptance criteria

1. Submitting index + time range returns the same style of report as dashboard RCA.
2. Optional filters narrow the search when those fields exist in ELK.
3. Invalid index / auth / timeout is shown clearly.
