# RCA Engine — User stories

Stories derived from [`../requirements.md`](../requirements.md). Architecture: [`../architecture.md`](../architecture.md).

**Phase 1 scope:** US-01 … US-05. US-06 (knowledge base) and US-07 (email) are out of this phase.

| ID | Title | v1? |
|---|---|---|
| [US-01](US-01-detect-and-record-incidents.md) | Detect and record kube-driven pod incidents (API only) | Yes |
| [US-02](US-02-classify-ignore-vs-incident.md) | Classify expected vs kube-driven replace/restart | Yes |
| [US-03](US-03-dashboard-incident-and-rca-button.md) | Show incident on dashboard and open RCA from ELK | Yes |
| [US-04](US-04-standalone-rca.md) | Standalone RCA by index and time | Yes |
| [US-05](US-05-configurable-log-patterns.md) | Configurable known-error pattern catalog | Yes |
| [US-06](US-06-per-app-known-issues-knowledge-base.md) | Per-app knowledge base of known issues over time | **No — follow-on** |
| [US-07](US-07-sre-email-notification.md) | Email SRE with incident + dashboard/Kibana links | **No — phase 2** |

**Not in v1 as a knowledge base:** recording an incident (US-01) only means the event is not lost when hops go green. Turning that history into “known issues for this app” is US-06.
