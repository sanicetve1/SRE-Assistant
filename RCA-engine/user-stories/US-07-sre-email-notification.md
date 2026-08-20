# US-07 — Email SRE with incident + dashboard/Kibana links

**Status:** Phase 2 (not v1)  
**Source:** RCA-engine requirements — future mail

## Story

As an SRE,  
I want a mail when a kube-driven pod recreate/restart is recorded,  
so that I do not have to be watching the dashboard, and I can open the RCA view and Kibana from the message.

## In scope

Mail (or webhook) includes:

- App, namespace, pod (old → new if known)
- Kube reason (or `unknown`)
- Time `T`
- Link to **this dashboard’s RCA** for the incident
- Kibana link for the same window

Wording: do **not** say “we are working on identifying RCA” unless a job actually started. While RCA is on-demand: incident recorded, open dashboard/Kibana to review.

Skip ignored classes from US-02. Dedupe flaps.

## Out of scope (v1)

- Sending mail before US-01/US-03 exist (nowhere for the link to land).
- LLM text in the mail.

## Acceptance criteria (when scheduled)

1. A kube-driven OOM incident can produce one mail with working dashboard and Kibana links.
2. A rollout-classified replace does not mail.
3. Repeated restarts in the cooldown window do not send a mail storm.
