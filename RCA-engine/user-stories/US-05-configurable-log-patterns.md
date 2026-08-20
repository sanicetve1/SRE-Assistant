# US-05 — Configurable known-error pattern catalog

**Status:** v1  
**Source:** RCA-engine requirements — known-issue catalog

## Story

As an operator,  
I want known log errors defined in a config file (YAML/JSON), not in engine code,  
so that I can add new patterns later and the RCA search will match them in the ELK window.

## In scope

Example rules:

```yaml
- id: java_oom
  title: Java OutOfMemoryError
  severity: high
  match: "OutOfMemoryError|java.lang.OutOfMemoryError"
- id: sql_timeout
  title: Slow / timed-out DB call
  match: "SQLTimeout|query timeout|JDBCException"
- id: gc_thrash
  title: GC pressure
  match: "Full GC|GC overhead"
```

- Engine runs every enabled rule against fetched lines.
- Report: which rules hit, count, first/last timestamp, sample lines.
- Unmatched ERROR/FATAL may appear in an “other” bucket.
- Rules should stay specific (not a generic `error` match).

## Out of scope

- Auto-learning new regex from incidents (that is closer to US-06).
- LLM classifying logs.

## Acceptance criteria

1. Adding a new rule and reloading config causes the next RCA run to match that pattern — no code change required for the matcher.
2. If no rule matches, kube facts (when present) and a small ERROR/FATAL sample still show.
