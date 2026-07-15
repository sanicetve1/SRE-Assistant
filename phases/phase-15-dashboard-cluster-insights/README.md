# Phase 15 — Dashboard cluster insights

> **Depends on:** Phase 13 (rich app/pod evidence); Phase 14 optional for traffic correlations
> **Unlocks:** Agent Phase 16 (approval + remediation)

## Goal

Cluster tab becomes a **pattern detector** — shared failing nodes, event spikes, and apps at risk.

## In scope

| Component | Notes |
|-----------|-------|
| `ClusterInsightScanner` | Rule-based correlations from app flows + events |
| Insights | Shared node across failing apps; same failure reason; namespace event spike |
| API | `GET /api/cluster/insights` or extend `/api/health?scope=cluster` |
| UI | Cluster tab sections: Platform / Correlations / Namespace activity / Apps at risk |
| Cross-links | Insight → scroll to app card or pre-fill chat |

## Out of scope

- ML anomaly detection
- Multi-cluster / ACM
- Live event tail

## Gate demo

1. **Cluster** tab shows “2 apps on node ip-10-0-…” when applicable
2. Warning event summary for `sanicetve1-dev` (top reasons)
3. Compact **Apps at risk** list links to Apps tab

## Tests

`tests/phase15/` — TC-151+
